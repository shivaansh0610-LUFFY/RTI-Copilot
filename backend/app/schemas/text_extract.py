from app.schemas.base import ApiModel


class ExtractedText(ApiModel):
    # One paragraph per line, in reading order -- the same shape
    # response_analysis.requests_from_questions already expects pasted questions in.
    text: str
