"""Turn a downloaded corpus file into passage-sized paragraphs.

extract_pages() returns the text of each page (a PDF page, or a whole HTML file as one page).
split_paragraphs() cuts one page's text into the paragraphs stored as `passages` rows.

Splitting on blank lines alone is not enough for this corpus: pypdf returns hard-wrapped lines
with no blank lines at all, so each page comes back as one 2,500-4,000 character chunk, while
the embedding model reads only its first 512 tokens (about 2,000 characters) and a whole page
is a blunt thing to cite. So paragraphs are rebuilt in three steps:
  1. cut at blank lines and at lines that open a clause ("(e)", "(iv)", "10.8.1", "6."),
  2. split any piece longer than MAX_CHARS at sentence boundaries,
  3. merge neighbouring pieces until a paragraph would pass TARGET_CHARS.
Paragraphs with no letters in them (a lone page number) are dropped.

A page with (almost) no text to split -- a scanned manual, a photocopied PIO reply -- is read
with PaddleOCR instead (after deskewing, denoising and binarizing the render), and so is a page
whose text came back garbled rather than missing (a bad font encoding in the scanning app's own
text layer). If PaddleOCR's own result still looks empty or garbled and USE_VISION_OCR is set,
that one page is re-read by a vision-capable model instead. See pdf_pages().
"""

import io
import logging
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO

from bs4 import BeautifulSoup
from pypdf import PdfReader
from pypdf.errors import PyPdfError

# pypdf logs one warning for every font it cannot fully decode (hundreds for the CPWD manuals).
# The text still extracts, so keep the console readable.
logging.getLogger("pypdf").setLevel(logging.ERROR)

# A page pypdf reads as emptier than this is treated as scanned, not blank, and sent to OCR.
# A handful of stray characters (a page number, a stamp) should not count as "has text".
OCR_THRESHOLD_CHARS = 20
# The resolution scanned pages are rendered at for OCR. A server can lower it with the OCR_DPI
# environment variable: the free Render plan (a tenth of a CPU) sets 200, which read a test reply
# just as well in about 60 s a page instead of 95 s.
OCR_DPI = 300

# A scanning app (Adobe Scan and others) can embed a text layer whose font encoding pypdf
# decodes wrong -- plenty of characters come back, so the OCR_THRESHOLD_CHARS check above never
# fires, but the "text" is gibberish ("Gxdi ent > d L2(u-4)..."). Real prose, in English or
# Hindi, uses a handful of extremely common function words constantly; a page this size with
# almost none of them is a decoding failure, not unusual writing, and is sent to OCR too.
GARBLED_WORD_RE = re.compile(r"[A-Za-zऀ-ॿ]+")
GARBLED_MIN_WORDS = 20  # too little text to judge the ratio confidently below this
# Only a page where nearly no real words survived is flagged. Clean, digitally made pages score
# far lower than one paragraph of prose suggests: TRAI's own RTI application and reply pages
# measured 0.12-0.20, CPWD manual pages as low as 0.036 -- lists, tables and headings use few
# function words. A cutoff of 0.25 sent every one of those to OCR, which is slow and ran the
# API out of memory on a 4-page application. A partly garbled scan (some pages measured
# 0.1-0.25) overlaps the clean range, so no cutoff catches it without flagging clean pages too;
# this one catches only real gibberish (the Adobe Scan page in the tests measures about 0).
GARBLED_MAX_COMMON_RATIO = 0.03
_COMMON_WORDS = frozenset(
    # English function words, frequent enough to appear in almost any real paragraph.
    "the of and to a in is for on that by with as this it be are was an at from or not will "
    "shall under section have has been can which these those i you we they he she".split()
    # Hindi function words, for replies and notices written in Devanagari.
    + "के की का है में को और से पर यह इस हैं भी ने कि एवं तथा एक सभी".split()
)


def _looks_garbled(text: str) -> bool:
    # Words of 1-2 letters are dropped: short garbled fragments coincidentally match one of
    # "he", "is", "at", "no"... often enough to mask real gibberish, where they are noise, not
    # signal -- a 3+ letter match like "the" or "section" is not a coincidence.
    words = [word for word in GARBLED_WORD_RE.findall(text.lower()) if len(word) >= 3]
    if len(words) < GARBLED_MIN_WORDS:
        return False
    common = sum(1 for word in words if word in _COMMON_WORDS)
    return common / len(words) < GARBLED_MAX_COMMON_RATIO

# PaddleOCR has no single model that reads Hindi and English well in the same pass (its
# multilingual Latin model misreads Devanagari, and vice versa), so a scanned page is run through
# both the English and the Devanagari recognizer and the two results are merged by position --
# see _recognize_text. Unlike Tesseract, PaddleOCR is a pure pip install: no system binary, no
# bundled tessdata/ directory. Its model weights download once (a few hundred MB) on first use and
# are cached under the process's home directory afterwards.
PADDLE_LANGS = ("en", "devanagari")
# Page rows are grouped for reading order by rounding each box's vertical centre to this many
# pixels, at the OCR_DPI render size -- fine enough to tell two real lines of text apart, coarse
# enough that one line's slightly uneven box heights still land in the same row.
OCR_ROW_HEIGHT = 20

TARGET_CHARS = 700
MAX_CHARS = 1200  # about 300-400 tokens, comfortably inside the 512 the embedding model reads
MIN_CHARS = 80  # a paragraph shorter than this (a heading, a page number) is merged forward

# A line that starts like this opens a new clause: "(e) ...", "(iv) ...", "10.8.1 ...", "6. ...".
# The cuts only need to be plausible: small pieces are merged back together afterwards.
CLAUSE_START = re.compile(r"\(\w{1,4}\)(?:\s|$)|\d+(?:\.\d+)+(?:\s|$)|\d+\.\s")
SENTENCE_BREAK = re.compile(r"(?<=[.;:?!])\s+")
BLANK_LINE = re.compile(r"\n\s*\n")
# Control characters other than whitespace: NUL (which PostgreSQL text cannot hold) and the
# stray \x01 bullet glyphs some PDFs carry.
CONTROL_CHARS = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")

# Page chrome on the PWD Delhi site: navigation, footer and the "DDOs" pop-up.
HTML_NOISE = ["script", "style", "noscript", "head", "nav", "header", "footer", "aside", "svg"]
HTML_NOISE_SELECTOR = ".modal"


class ExtractionError(ValueError):
    """A corpus file could not be read."""


def extract_pages(path: Path) -> list[str]:
    """The text of each page: one entry per PDF page, a single entry for an HTML file."""
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return pdf_pages(path)
    if suffix in (".html", ".htm"):
        return [html_text(path.read_bytes())]
    raise ExtractionError(f"unsupported file type {suffix or '(none)'}: {path.name}")


def pdf_pages(source: Path | BinaryIO, ocr_used: list[bool] | None = None) -> list[str]:
    """The text of each page of a PDF file, or of PDF bytes held in a binary stream.

    A page pypdf finds (almost) no text on is assumed scanned, not blank, and OCR'd instead --
    a photocopied PIO reply or an old scanned manual has no selectable text at all, but is still
    a real document a citizen needs read. So is a page pypdf found plenty of characters on but
    that reads as gibberish (see _looks_garbled): some scanning apps embed a text layer pypdf
    decodes wrong, which this threshold alone would never catch. When `ocr_used` is given, one
    bool is appended per page: whether that page was sent to OCR (regardless of whether OCR then
    found anything)."""
    name = source.name if isinstance(source, Path) else "downloaded PDF"
    data = source.read_bytes() if isinstance(source, Path) else source.read()
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = []
        for number, page in enumerate(reader.pages, start=1):
            try:
                text = page.extract_text() or ""
            except Exception as error:  # pypdf raises many types on damaged pages; say which page
                raise ExtractionError(f"{name}: could not read page {number}: {error}") from error
            needs_ocr = len(text.strip()) < OCR_THRESHOLD_CHARS or _looks_garbled(text)
            if needs_ocr:
                text = _ocr_page(data, number - 1) or text
            if ocr_used is not None:
                ocr_used.append(needs_ocr)
            pages.append(text)
        return pages
    except PyPdfError as error:
        raise ExtractionError(f"{name}: not a readable PDF: {error}") from error


@lru_cache
def _paddle_engine(lang: str):
    from paddleocr import PaddleOCR  # heavy import (loads model weights); deferred until needed

    # Angle classification and deskewing are not asked of PaddleOCR itself: _preprocess_for_ocr
    # already straightens the page first, so this just runs detection + recognition.
    return PaddleOCR(lang=lang)


def _preprocess_for_ocr(image_bytes: bytes):
    """Deskew, denoise and binarize a scanned page before OCR reads it, as a PIL Image.

    A classical OCR engine has far less language understanding than a person (or a vision model)
    to recover from a misread character, so the image quality it's given matters more. A page
    photographed with a phone (Adobe Scan and the like, rather than a flatbed scanner) is rarely
    held perfectly straight, often under uneven lighting, and sometimes rendered too small to
    read -- all three measurably hurt accuracy, and none of them are things the OCR engine itself
    corrects for. Returns None if the bytes can't be decoded as an image, so the caller can fall
    back to handing OCR the untouched render instead.
    """
    import cv2
    import numpy as np
    from PIL import Image

    array = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(array, cv2.IMREAD_GRAYSCALE)
    if image is None:
        return None

    # A low-DPI render's text can be too small for Tesseract to resolve reliably; a page that's
    # already a reasonable size is left alone rather than upscaled for nothing.
    height, width = image.shape
    if width < 1500:
        scale = 1500 / width
        image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)

    # A phone sensor's noise would otherwise survive thresholding below as speckles the
    # threshold turns into false "ink".
    image = cv2.fastNlMeansDenoising(image, h=10)

    # Otsu thresholding binarizes using the image's own contrast rather than one fixed cutoff,
    # which copes with a photo's uneven lighting far better than a hard threshold would.
    _, binary = cv2.threshold(image, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Deskew: minAreaRect on the ink pixels finds the page's tilt. A near-zero angle is left
    # alone rather than risked on a page that was already straight -- minAreaRect's angle is
    # noisy right around 0.
    coords = cv2.findNonZero(255 - binary)
    if coords is not None:
        angle = cv2.minAreaRect(coords)[-1]
        angle = -(90 + angle) if angle < -45 else -angle
        if abs(angle) > 0.5:
            center = (binary.shape[1] // 2, binary.shape[0] // 2)
            matrix = cv2.getRotationMatrix2D(center, angle, 1.0)
            # Nearest-neighbour, not cubic: the image is already binary, and a smoothing
            # interpolation would reintroduce grey halos around the text it took thresholding
            # to remove.
            binary = cv2.warpAffine(
                binary,
                matrix,
                (binary.shape[1], binary.shape[0]),
                flags=cv2.INTER_NEAREST,
                borderMode=cv2.BORDER_REPLICATE,
            )

    return Image.fromarray(binary)


def _paddle_lines(image_array, lang: str) -> list[dict]:
    """One dict per text line PaddleOCR found with this language's model: box (x1, y1, x2, y2)
    and the recognized text and confidence score."""
    result = _paddle_engine(lang).ocr(image_array)
    lines = []
    for box, (text, score) in (result[0] or []) if result else []:
        xs, ys = [point[0] for point in box], [point[1] for point in box]
        lines.append({"box": (min(xs), min(ys), max(xs), max(ys)), "text": text, "score": score})
    return lines


def _box_overlap(a: tuple, b: tuple) -> float:
    """How much of the smaller of two boxes the other one covers, 0 (none) to 1 (fully inside)."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1, ix2, iy2 = max(ax1, bx1), max(ay1, by1), min(ax2, bx2), min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    intersection = (ix2 - ix1) * (iy2 - iy1)
    smaller = min((ax2 - ax1) * (ay2 - ay1), (bx2 - bx1) * (by2 - by1))
    return intersection / smaller if smaller else 0.0


def _merge_paddle_lines(en_lines: list[dict], hi_lines: list[dict]) -> list[dict]:
    """en_lines and hi_lines, with same-spot duplicates resolved to whichever model was more
    confident -- each is a full pass over the same page, one reading it as English/Latin text and
    the other as Devanagari, so a line correctly read by one looks like noise to the other."""
    merged = list(en_lines)
    for hindi_line in hi_lines:
        rival = next((line for line in merged if _box_overlap(line["box"], hindi_line["box"]) > 0.5), None)
        if rival is None:
            merged.append(hindi_line)
        elif hindi_line["score"] > rival["score"]:
            merged[merged.index(rival)] = hindi_line
    return merged


def _reading_order_text(lines: list[dict]) -> str:
    """lines reassembled into a page of text: top-to-bottom rows, left-to-right within a row."""
    rows: dict[int, list[tuple[float, str]]] = {}
    for line in lines:
        x1, y1, _, y2 = line["box"]
        row = round((y1 + y2) / 2 / OCR_ROW_HEIGHT)
        rows.setdefault(row, []).append((x1, line["text"]))
    return "\n".join(
        " ".join(text for _, text in sorted(row_lines)) for _, row_lines in sorted(rows.items())
    )


def _recognize_text(image_bytes: bytes) -> str:
    """The text PaddleOCR reads off one page image, in English and Hindi together.

    Hindi alongside English: this app drafts in Hindi too, and a government reply or notice
    (like a PWD Delhi / Bihar order) is as likely to be in Devanagari as in English. PaddleOCR has
    no single model that reads both scripts well in one pass, so the page is read once per
    language and the results merged by position; see _merge_paddle_lines."""
    import numpy as np
    from PIL import Image

    image = _preprocess_for_ocr(image_bytes) or Image.open(io.BytesIO(image_bytes))
    array = np.array(image.convert("RGB"))
    lines = _merge_paddle_lines(_paddle_lines(array, "en"), _paddle_lines(array, "devanagari"))
    return _reading_order_text(lines)


def _read_with_vision_model(image_bytes: bytes) -> str:
    """The text a vision-capable LLM reads off one page image, or "" if that call fails.

    Only reached when use_vision_ocr is on and PaddleOCR's own result still looks empty or
    garbled -- see _ocr_page. A vision model handles a noisy photo (skew, shadows, blur) far
    better than PaddleOCR, but it's a paid call, so it's never the first thing tried."""
    from app.services import llm

    try:
        return llm.read_image_text(image_bytes)
    except Exception:
        logging.getLogger(__name__).warning("Vision-model OCR failed", exc_info=True)
        return ""


def _ocr_page(pdf_bytes: bytes, page_index: int) -> str:
    """The text OCR reads off one rendered page, or "" if OCR itself fails.

    OCR failing (a corrupt page, PaddleOCR's models not having downloaded) should not take down
    extraction for a PDF that is otherwise fine -- the page just comes back with whatever little
    text pypdf found, same as before OCR existed."""
    import pymupdf  # renders the page without needing a system PDF tool like poppler
    from app.config import get_settings

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
            pixmap = doc[page_index].get_pixmap(dpi=int(os.environ.get("OCR_DPI") or OCR_DPI))
            image_bytes = pixmap.tobytes("png")
        text = _recognize_text(image_bytes)
        if get_settings().use_vision_ocr and (len(text.strip()) < OCR_THRESHOLD_CHARS or _looks_garbled(text)):
            text = _read_with_vision_model(image_bytes) or text
        return text
    except Exception:
        logging.getLogger(__name__).warning("OCR failed on page %d", page_index + 1, exc_info=True)
        return ""
    finally:
        # MuPDF keeps what it decoded in a cache that outlives the document, about 20 MB more
        # per scanned page: a 20-page scan overran a 512 MB server. Emptied here, the process
        # stays flat however many pages are read.
        pymupdf.TOOLS.store_shrink(100)


def html_text(raw: bytes) -> str:
    """The visible text of a page with its chrome removed. Table rows become one line each."""
    soup = BeautifulSoup(raw, "html.parser")
    for tag in soup(HTML_NOISE):
        tag.decompose()
    for tag in soup.select(HTML_NOISE_SELECTOR):
        tag.decompose()
    for row in soup.find_all("tr"):
        cells = (cell.get_text(" ", strip=True) for cell in row.find_all(["th", "td"]))
        row.replace_with("\n\n" + " | ".join(cell for cell in cells if cell) + "\n\n")
    return soup.get_text("\n\n")


def split_paragraphs(page_text: str) -> list[str]:
    """Cut one page into paragraphs of roughly TARGET_CHARS, none longer than MAX_CHARS."""
    pieces = []
    for unit in _units(_strip_unstorable(page_text)):
        pieces.extend(_split_oversized(unit))
    return [paragraph for paragraph in _merge(pieces) if any(char.isalpha() for char in paragraph)]


def split_clauses(page_text: str) -> list[str]:
    """Like split_paragraphs but with no merging: one piece per clause or numbered point.

    For a PIO's reply, where each numbered answer must be citable on its own; corpus passages
    are merged instead because a lone clause is too little for the embedding model."""
    pieces = []
    for unit in _units(_strip_unstorable(page_text)):
        pieces.extend(_split_oversized(unit))
    return [piece for piece in pieces if any(char.isalpha() for char in piece)]


def _strip_unstorable(text: str) -> str:
    # psycopg cannot encode lone surrogates, which turn up in some PDFs.
    return CONTROL_CHARS.sub(" ", text).encode("utf-8", "ignore").decode("utf-8")


def _units(text: str) -> list[str]:
    units = []
    for block in BLANK_LINE.split(text):
        lines: list[str] = []
        for line in block.splitlines():
            line = line.strip()
            if not line:
                continue
            if lines and CLAUSE_START.match(line):
                units.append(" ".join(lines))
                lines = []
            lines.append(line)
        if lines:
            units.append(" ".join(lines))
    return [cleaned for unit in units if (cleaned := " ".join(unit.split()))]


def _split_oversized(unit: str) -> list[str]:
    if len(unit) <= MAX_CHARS:
        return [unit]
    pieces = []
    for sentence in SENTENCE_BREAK.split(unit):
        while len(sentence) > MAX_CHARS:
            cut = sentence.rfind(" ", 0, MAX_CHARS)
            cut = cut if cut > 0 else MAX_CHARS
            pieces.append(sentence[:cut])
            sentence = sentence[cut:].lstrip()
        if sentence:
            pieces.append(sentence)
    return pieces


def _merge(pieces: list[str]) -> list[str]:
    paragraphs: list[str] = []
    current = ""
    for piece in pieces:
        joined = len(current) + 1 + len(piece)
        if current and joined > TARGET_CHARS and (len(current) >= MIN_CHARS or joined > MAX_CHARS):
            paragraphs.append(current)
            current = piece
        else:
            current = f"{current} {piece}" if current else piece
    if current:
        paragraphs.append(current)
    return paragraphs
