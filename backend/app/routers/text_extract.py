from fastapi import APIRouter, File, HTTPException, UploadFile

from app.schemas import ExtractedText
from app.services import response_analysis

router = APIRouter(tags=["text-extract"])


@router.post("/extract-text", response_model=ExtractedText)
def extract_text(file: UploadFile = File(...)) -> ExtractedText:
    """Read a PDF or .txt file -- e.g. a citizen's own RTI application, filed elsewhere, that they
    want to supply when analysing a reply to it -- and return its text, one paragraph per line.
    Reuses response_analysis.read_reply, which already does this (OCR included) for the reply
    file itself; requests_from_questions expects pasted text in exactly this shape."""
    data = file.file.read(response_analysis.MAX_BYTES + 1)
    try:
        _, passages, _ = response_analysis.read_reply(file.filename or "", data)
    except response_analysis.UnreadableReply as error:
        raise HTTPException(422, str(error)) from error
    return ExtractedText(text=response_analysis.questions_only("\n".join(passage.text for passage in passages)))
