import io

import pytest
from corpus_support import clause, make_pdf

from ingest import extract
from ingest.extract import (
    MAX_CHARS,
    MIN_CHARS,
    TARGET_CHARS,
    ExtractionError,
    extract_pages,
    html_text,
    pdf_pages,
    split_paragraphs,
)

# Captured before conftest's no_real_ocr autouse fixture stubs extract._recognize_text for every
# test, so the one test that exercises its real body still can.
REAL_RECOGNIZE_TEXT = extract._recognize_text


# --- split_paragraphs -------------------------------------------------------------------------


def test_empty_page_has_no_paragraphs():
    assert split_paragraphs("") == []
    assert split_paragraphs("  \n\n \n") == []


def test_short_page_is_one_paragraph_with_lines_joined():
    page = "(1) A person who desires\nto obtain information\nshall make a request."
    assert split_paragraphs(page) == ["(1) A person who desires to obtain information shall make a request."]


def test_clauses_are_split_apart_once_they_are_big_enough():
    first, second, third = clause("a", 400), clause("b", 400), clause("c", 400)
    # No blank lines, like pypdf's output: the clause markers are the only structure.
    page = "\n".join([first, second, third])

    assert split_paragraphs(page) == [first, second, third]


def test_small_clauses_are_merged_into_one_paragraph():
    page = "(a) first thing;\n(b) second thing;\n(c) third thing."

    assert split_paragraphs(page) == ["(a) first thing; (b) second thing; (c) third thing."]


@pytest.mark.parametrize(
    "marker", ["(e) word", "(iv) word", "(12) word", "10.8 word", "10.8.1 word", "6. word", "(a)"]
)
def test_clause_markers_start_a_new_piece(marker):
    before, after = clause("z", TARGET_CHARS - 20), marker + " " + "x" * (TARGET_CHARS // 2)

    paragraphs = split_paragraphs(before + "\n" + after)

    assert len(paragraphs) == 2
    assert paragraphs[1].startswith(marker)


def test_blank_lines_separate_pieces_too():
    first, second = "x" * (TARGET_CHARS - 100), "y" * (TARGET_CHARS - 100)

    assert split_paragraphs(f"{first}\n\n{second}") == [first, second]


def test_a_long_unbroken_page_is_cut_at_sentence_ends_under_the_limit():
    sentence = "The authority shall dispose of the request within thirty days. "
    page = "\n".join([sentence * 12] * 4)  # no clause markers, nothing but sentences

    paragraphs = split_paragraphs(page)

    assert len(paragraphs) > 1
    assert all(len(paragraph) <= MAX_CHARS for paragraph in paragraphs)
    assert all(paragraph.endswith("days.") for paragraph in paragraphs)  # cut between sentences
    assert " ".join(paragraphs) == " ".join(page.split())  # nothing lost, nothing repeated


def test_one_enormous_word_run_is_still_cut():
    paragraphs = split_paragraphs("word " * 1000)

    assert all(len(paragraph) <= MAX_CHARS for paragraph in paragraphs)
    assert " ".join(paragraphs).split() == ["word"] * 1000


def test_a_page_number_is_merged_into_the_text_that_follows():
    # Page 12 of the RTI Act starts with its number, then a clause that only just fits.
    page = "12\n" + clause("a", TARGET_CHARS - 1)

    paragraphs = split_paragraphs(page)

    assert len(paragraphs) == 1
    assert paragraphs[0].startswith("12 (a)")
    assert len(paragraphs[0]) <= MAX_CHARS


def test_a_page_with_only_a_number_has_no_paragraphs():
    assert split_paragraphs("16\n") == []


def test_short_paragraph_is_kept_when_it_follows_a_full_one():
    full, tail = clause("a", TARGET_CHARS - 10), "(b) Short but real."
    assert len(tail) < MIN_CHARS

    assert split_paragraphs(full + "\n" + tail) == [full, tail]


def test_text_that_postgres_cannot_store_is_cleaned():
    page = "(a) before\x00after \x01bullet\n(b) lone \ud800 surrogate"

    paragraphs = split_paragraphs(page)

    text = " ".join(paragraphs)
    assert "\x00" not in text and "\x01" not in text
    assert "\ud800" not in text
    assert "before after" in text and "bullet" in text
    text.encode("utf-8")  # what psycopg does before sending it


def test_paragraph_sizes_on_realistic_text():
    page = "\n".join(clause(str(index), 120 + index * 7) for index in range(1, 40))

    paragraphs = split_paragraphs(page)

    assert all(len(paragraph) <= MAX_CHARS for paragraph in paragraphs)
    assert all(len(paragraph) >= MIN_CHARS for paragraph in paragraphs[:-1])
    assert all(len(paragraph) <= TARGET_CHARS for paragraph in paragraphs)


# --- extract_pages ----------------------------------------------------------------------------


def test_pdf_pages_come_back_in_order(tmp_path):
    path = tmp_path / "act.pdf"
    path.write_bytes(make_pdf([["First page line one", "line two"], [], ["Third page"]]))

    pages = extract_pages(path)

    assert len(pages) == 3
    assert "First page line one" in pages[0] and "line two" in pages[0]
    assert pages[1].strip() == ""
    assert "Third page" in pages[2]


def test_pdf_pages_can_read_a_stream_as_well_as_a_file():
    stream = io.BytesIO(make_pdf([["First page"], ["Second page"]]))

    pages = pdf_pages(stream)

    assert len(pages) == 2
    assert "First page" in pages[0] and "Second page" in pages[1]


def test_a_stream_that_is_not_a_pdf_is_reported():
    with pytest.raises(ExtractionError, match="downloaded PDF: not a readable PDF"):
        pdf_pages(io.BytesIO(b"this is not a pdf at all"))


def test_pdf_with_parentheses_in_the_text(tmp_path):
    path = tmp_path / "act.pdf"
    path.write_bytes(make_pdf([["Section 4(1)(b) of the Act"]]))

    assert "4(1)(b)" in extract_pages(path)[0]


def test_a_file_that_is_not_a_pdf_is_reported(tmp_path):
    path = tmp_path / "broken.pdf"
    path.write_bytes(b"this is not a pdf at all")

    with pytest.raises(ExtractionError, match="broken.pdf"):
        extract_pages(path)


def test_unsupported_file_types_are_reported(tmp_path):
    path = tmp_path / "scan.png"
    path.write_bytes(b"\x89PNG")

    with pytest.raises(ExtractionError, match="unsupported file type .png"):
        extract_pages(path)


def test_missing_file_is_an_os_error(tmp_path):
    with pytest.raises(OSError):
        extract_pages(tmp_path / "missing.pdf")


# --- OCR fallback -------------------------------------------------------------------------------


def test_a_page_with_almost_no_text_is_read_with_ocr(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: calls.append(1) or "Scanned text")
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))  # a blank page: nothing for pypdf to find

    assert pdf_pages(path) == ["Scanned text"]
    assert len(calls) == 1


def test_a_page_with_real_text_is_never_sent_to_ocr(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: "should never appear")
    path = tmp_path / "real.pdf"
    path.write_bytes(make_pdf([["Plenty of real selectable text right here, well past the OCR threshold."]]))

    pages = pdf_pages(path)

    assert "should never appear" not in pages[0]


def test_ocr_failure_leaves_the_page_as_pypdf_found_it(monkeypatch, tmp_path):
    def _broken(image_bytes):
        raise RuntimeError("OCR model failed to load")

    monkeypatch.setattr(extract, "_recognize_text", _broken)
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))

    assert pdf_pages(path) == [""]


@pytest.mark.parametrize("setting, dpi", [(None, 300), ("", 300), ("200", 200)], ids=["unset", "empty", "200"])
def test_ocr_renders_at_300_dpi_unless_the_server_sets_ocr_dpi(monkeypatch, tmp_path, setting, dpi):
    import pymupdf
    from PIL import Image

    widths = []

    def _read(image_bytes):
        widths.append(Image.open(io.BytesIO(image_bytes)).width)
        return "Scanned text"

    monkeypatch.setattr(extract, "_recognize_text", _read)
    if setting is None:
        monkeypatch.delenv("OCR_DPI", raising=False)
    else:
        monkeypatch.setenv("OCR_DPI", setting)
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))

    assert pdf_pages(path) == ["Scanned text"]
    page_width_in_points = pymupdf.open(path)[0].rect.width
    assert widths[0] == pytest.approx(page_width_in_points / 72 * dpi, abs=1)


def test_the_pdf_cache_is_emptied_after_every_ocr_page(monkeypatch, tmp_path):
    # Otherwise MuPDF's cache grows about 20 MB per scanned page, and a long scanned reply runs a
    # small (512 MB) server out of memory.
    import pymupdf

    shrinks = []
    monkeypatch.setattr(pymupdf.TOOLS, "store_shrink", lambda percent: shrinks.append(percent))
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: "Scanned text")
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[], [], []]))

    assert pdf_pages(path) == ["Scanned text"] * 3
    assert shrinks == [100, 100, 100]


def test_the_pdf_cache_is_emptied_even_when_ocr_fails(monkeypatch, tmp_path):
    import pymupdf

    shrinks = []
    monkeypatch.setattr(pymupdf.TOOLS, "store_shrink", lambda percent: shrinks.append(percent))

    def _broken(image_bytes):
        raise RuntimeError("OCR model failed to load")

    monkeypatch.setattr(extract, "_recognize_text", _broken)
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))

    assert pdf_pages(path) == [""]
    assert shrinks == [100]


# A real Adobe Scan page whose embedded text layer pypdf decoded wrong: plenty of characters,
# almost none of them forming a real word, so OCR_THRESHOLD_CHARS alone never catches it.
GARBLED_PAGE = (
    "Gxdi ent > d L2(u-4) Decay L(o) (o-3 -4) - 0- 0(-3) 82) Given: no D 08 |0-25 J0-2y E pochs "
    "- 0,4,5,12, 15 A+ cepoch O epoch y o n, 0-08 x/0. 25) dw dL 2(o -) -8 da Pox fox n- l-2 L Cwi) "
    "(9 6-4) e poch 5 he no x h 0 02 epoch 12 epoch is h,s :2 Srep si2e ls 5, LR decxeas ed evexy "
    "Sepochs. At epo ch 5: i sst devcthon( 008 D-0 2) 2h ed vcton (o0290 005) SO, epoch 12 6,3)"
)


def test_a_page_with_a_garbled_text_layer_is_sent_to_ocr(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: "Recovered by OCR")
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[GARBLED_PAGE]]))

    assert pdf_pages(path) == ["Recovered by OCR"]


def test_a_short_unusual_page_is_not_mistaken_for_garbled(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: "should never appear")
    path = tmp_path / "real.pdf"
    # Fewer than GARBLED_MIN_WORDS words and no common function words, but genuinely just a
    # short heading -- too little text to judge the ratio, so it is trusted as-is.
    path.write_bytes(make_pdf([["CPWD Works Manual 2014 Chapter Nine Annexure Twelve"]]))

    assert "should never appear" not in pdf_pages(path)[0]


# Shaped like the first page of a real online RTI application (TRAI's, Sept 2025): labelled
# fields and terse questions, so few "the/of/and" -- it measured 0.18, a clean page, not garbled.
FORM_LIKE_PAGE = (
    "RTI REQUEST DETAILS Registration Number TRAOI Date Receipt Transferred From Department "
    "Telecommunications Type Receipt Online Receipt Language Request English Name Gender Male "
    "Address Pincode State Delhi Country India Phone Number Mobile Number Email Status Urban "
    "Education Status Graduate Above Poverty Line Citizenship Indian Amount Paid Mode Payment "
    "Payment Gateway Request Pertains Information Sought What data privacy clauses provisions "
    "mandated by the Department Authority that telecom operators must comply with while handling "
    "subscriber data including mobile numbers usage patterns location"
)


def test_a_clean_form_like_page_is_not_sent_to_ocr(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: "should never appear")
    path = tmp_path / "application.pdf"
    path.write_bytes(make_pdf([[FORM_LIKE_PAGE]]))

    assert "should never appear" not in pdf_pages(path)[0]


# --- OCR image preprocessing ------------------------------------------------------------------


def test_preprocessing_straightens_a_skewed_noisy_image():
    import numpy as np
    from PIL import Image, ImageDraw

    # A small, skewed, noisy page: well below 1500px wide, rotated 8 degrees, with random
    # per-pixel noise -- a stand-in for a phone photo instead of a flatbed scan.
    canvas = Image.new("L", (600, 300), color=255)
    draw = ImageDraw.Draw(canvas)
    draw.text((40, 120), "GOVERNMENT OF DELHI PUBLIC WORKS DEPARTMENT", fill=0)
    skewed = canvas.rotate(8, fillcolor=255, expand=True)
    noisy = np.array(skewed).astype("int16")
    noisy += np.random.default_rng(0).integers(-20, 20, size=noisy.shape)
    image = Image.fromarray(noisy.clip(0, 255).astype("uint8"))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    processed = extract._preprocess_for_ocr(buffer.getvalue())

    assert processed is not None
    assert processed.width >= 1500  # upscaled from the original 600-ish px
    # Binarized: (almost) only pure black and pure white pixels remain.
    values = set(np.array(processed).flatten().tolist())
    assert values <= {0, 255}


def test_preprocessing_returns_none_for_bytes_that_are_not_an_image():
    assert extract._preprocess_for_ocr(b"not an image") is None


def test_recognize_text_falls_back_to_the_untouched_image_when_preprocessing_fails(monkeypatch):
    # conftest's no_real_ocr fixture stubs extract._recognize_text itself for every test (so no
    # test accidentally downloads/loads a real PaddleOCR model); this is the one test of that
    # function's own body, so it calls the real implementation captured before any test patched it.
    seen_arrays = []

    def _fake_lines(array, lang):
        seen_arrays.append(array)
        return [{"box": (1, 1, 9, 9), "text": f"{lang} text", "score": 0.9}]

    from PIL import Image

    monkeypatch.setattr(extract, "_preprocess_for_ocr", lambda image_bytes: None)
    monkeypatch.setattr(extract, "_paddle_lines", _fake_lines)

    page = Image.new("L", (10, 10), color=255)
    buffer = io.BytesIO()
    page.save(buffer, format="PNG")

    assert REAL_RECOGNIZE_TEXT(buffer.getvalue()) == "en text"
    assert len(seen_arrays) == 2  # once for the English pass, once for the Devanagari pass


# --- Merging the English and Devanagari OCR passes ---------------------------------------------


def test_overlapping_lines_keep_whichever_language_model_was_more_confident():
    en_lines = [{"box": (10, 10, 100, 30), "text": "garbled english guess", "score": 0.4}]
    hi_lines = [{"box": (12, 11, 98, 29), "text": "सही पाठ", "score": 0.9}]

    merged = extract._merge_paddle_lines(en_lines, hi_lines)

    assert merged == [hi_lines[0]]


def test_overlapping_lines_keep_the_english_guess_when_it_is_more_confident():
    en_lines = [{"box": (10, 10, 100, 30), "text": "Ministry of Housing", "score": 0.95}]
    hi_lines = [{"box": (12, 11, 98, 29), "text": "noise", "score": 0.2}]

    merged = extract._merge_paddle_lines(en_lines, hi_lines)

    assert merged == [en_lines[0]]


def test_lines_in_different_places_are_both_kept():
    en_lines = [{"box": (10, 10, 100, 30), "text": "English heading", "score": 0.9}]
    hi_lines = [{"box": (10, 200, 100, 220), "text": "हिन्दी पैराग्राफ", "score": 0.9}]

    merged = extract._merge_paddle_lines(en_lines, hi_lines)

    assert merged == en_lines + hi_lines


def test_reading_order_runs_top_to_bottom_then_left_to_right():
    lines = [
        {"box": (200, 10, 300, 30), "text": "top-right"},
        {"box": (10, 10, 100, 30), "text": "top-left"},
        {"box": (10, 400, 100, 420), "text": "bottom"},
    ]

    assert extract._reading_order_text(lines) == "top-left top-right\nbottom"


# --- Vision-model OCR fallback ------------------------------------------------------------------


def test_a_page_still_garbled_after_paddleocr_is_sent_to_a_vision_model(monkeypatch, tmp_path):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "use_vision_ocr", True)
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: GARBLED_PAGE)
    monkeypatch.setattr(extract, "_read_with_vision_model", lambda image_bytes: "Read by the vision model")
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))  # forces the OCR path regardless of pypdf's own result

    assert pdf_pages(path) == ["Read by the vision model"]


def test_the_vision_fallback_is_never_reached_when_paddleocr_already_read_the_page(monkeypatch, tmp_path):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "use_vision_ocr", True)
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: "Clean PaddleOCR text, read just fine.")
    monkeypatch.setattr(
        extract,
        "_read_with_vision_model",
        lambda image_bytes: (_ for _ in ()).throw(AssertionError("should never be called")),
    )
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))

    assert pdf_pages(path) == ["Clean PaddleOCR text, read just fine."]


def test_the_vision_fallback_is_off_unless_use_vision_ocr_is_set(monkeypatch, tmp_path):
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: GARBLED_PAGE)
    monkeypatch.setattr(
        extract,
        "_read_with_vision_model",
        lambda image_bytes: (_ for _ in ()).throw(AssertionError("should never be called")),
    )
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))

    assert pdf_pages(path) == [GARBLED_PAGE]


def test_a_vision_model_call_that_fails_leaves_paddleocrs_own_text(monkeypatch, tmp_path):
    from app.config import get_settings
    from app.services import llm

    monkeypatch.setattr(get_settings(), "use_vision_ocr", True)
    monkeypatch.setattr(extract, "_recognize_text", lambda image_bytes: GARBLED_PAGE)
    monkeypatch.setattr(
        llm, "read_image_text", lambda image_bytes: (_ for _ in ()).throw(RuntimeError("no API key"))
    )
    path = tmp_path / "scan.pdf"
    path.write_bytes(make_pdf([[]]))

    assert pdf_pages(path) == [GARBLED_PAGE]


# --- HTML -------------------------------------------------------------------------------------

PAGE = b"""<html><head><title>Site title</title><style>p {color: red}</style></head>
<body>
<nav><a href="/">Home</a><a href="/about">About Us</a></nav>
<header>Toll free 1908</header>
<script>var tracking = 1;</script>
<h1>MANUAL - 5</h1>
<p>Rules and manuals for discharging <b>functions</b>.</p>
<table>
  <tr><th>S. No.</th><th>Name of the manual</th></tr>
  <tr><td>3</td><td>CPWD Works Manual 2014</td></tr>
  <tr><td>4</td><td>CPWD Maintenance Manual 2012</td></tr>
</table>
<div class="modal"><div>List of Cheque DDO's</div></div>
<footer>copyright Sparx IT</footer>
</body></html>"""


def test_html_keeps_the_content_and_drops_the_page_chrome():
    text = html_text(PAGE)

    for kept in ["MANUAL - 5", "Rules and manuals for discharging", "CPWD Works Manual 2014"]:
        assert kept in text
    for dropped in ["Home", "About Us", "Toll free", "tracking", "color: red", "Site title", "DDO", "Sparx"]:
        assert dropped not in text


def test_html_table_rows_stay_on_one_line():
    paragraphs = split_paragraphs(html_text(PAGE))

    assert len(paragraphs) == 1
    assert "3 | CPWD Works Manual 2014 4 | CPWD Maintenance Manual 2012" in paragraphs[0]
    assert "S. No. | Name of the manual" in paragraphs[0]


def test_html_file_is_a_single_page(tmp_path):
    path = tmp_path / "page.html"
    path.write_bytes(PAGE)

    assert extract_pages(path) == [html_text(PAGE)]


def test_html_in_another_encoding_is_decoded(tmp_path):
    path = tmp_path / "page.htm"
    path.write_bytes('<html><head><meta charset="utf-8"></head><body><p>नमस्ते Delhi</p></body></html>'.encode())

    assert "नमस्ते Delhi" in extract_pages(path)[0]
