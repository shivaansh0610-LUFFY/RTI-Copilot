"""Thin wrapper around the Groq API (free tier, OpenAI-compatible) for
structured JSON generation.

Keeping this as one function means swapping providers later touches only this
file, not the callers in app/services/drafting.
"""

import base64
import json
import re
from functools import lru_cache

from groq import Groq

from app.config import get_settings

# Free on Groq's free tier as of this writing; no credit card required.
DEFAULT_MODEL = "openai/gpt-oss-120b"

VISION_OCR_PROMPT = (
    "Transcribe every word of readable text on this scanned document page exactly as written, "
    "in reading order, including any Hindi (Devanagari) text. Output the transcription only -- "
    "no commentary, no markdown, no description of the page."
)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


# Every call runs inside a citizen's request, and every caller falls back to a safe default on
# failure, so a slow call should fail fast rather than hold the page (the SDK default is 60 s
# with 2 retries).
TIMEOUT_SECONDS = 45.0
MAX_RETRIES = 1


@lru_cache
def _client() -> Groq:
    return Groq(api_key=get_settings().llm_api_key, timeout=TIMEOUT_SECONDS, max_retries=MAX_RETRIES)


def complete_json(system: str, user: str, *, max_tokens: int = 2000) -> list | dict:
    """Send a prompt and parse the reply as JSON.

    Raises ValueError if the model didn't return parseable JSON, so callers can
    decide how to handle that (e.g. fall back to a safe default) instead of this
    wrapper deciding for them.
    """
    settings = get_settings()
    response = _client().chat.completions.create(
        model=settings.llm_model or DEFAULT_MODEL,
        max_tokens=max_tokens,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    text = response.choices[0].message.content or ""
    cleaned = _FENCE_RE.sub("", text.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Model did not return valid JSON: {text!r}") from exc


def read_image_text(image_bytes: bytes) -> str:
    """Transcribe one page image with a vision-capable model.

    Only reached as a fallback for a scanned page PaddleOCR still can't read (see
    ingest.extract.pdf_pages): a vision model reads a noisy photo far better than a character
    recognizer with no language understanding, but costs a paid call, so PaddleOCR runs first.
    Raises ValueError if no vision_model is configured, same as callers that need one.
    """
    settings = get_settings()
    if not settings.vision_model:
        raise ValueError("use_vision_ocr is on but no vision_model is configured")
    data_url = "data:image/png;base64," + base64.b64encode(image_bytes).decode("ascii")
    response = _client().chat.completions.create(
        model=settings.vision_model,
        max_tokens=4000,
        messages=[
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": VISION_OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    )
    return (response.choices[0].message.content or "").strip()
