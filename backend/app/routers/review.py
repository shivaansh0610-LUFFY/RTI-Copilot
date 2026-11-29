from fastapi import APIRouter, HTTPException

from app.config import get_settings
from app.schemas.review import AppliedFix, DraftReview, FixBody, ReviewBody
from app.services import pio_fix, pio_review

router = APIRouter(tags=["review"])


@router.post("/review-draft", response_model=DraftReview, response_model_exclude_none=True)
def review_draft(body: ReviewBody) -> DraftReview:
    """PIO review of a whole application: the wizard's draft, or one pasted in. Needs no case
    and stores nothing."""
    return pio_review.review_draft(body.draft_text, use_ai=get_settings().use_llm_drafting)


@router.post("/review-draft/fix", response_model=AppliedFix, response_model_exclude_none=True)
def apply_fix(body: FixBody) -> AppliedFix:
    """Fix one failed check of the PIO review, changing the letter only there, and review the
    fixed letter on the fixed rules. Needs no case and stores nothing: the page decides whether
    to use the fixed text."""
    try:
        return pio_fix.apply_fix(
            body.draft_text,
            body.check_id,
            detail=body.detail,
            avoid=body.avoid,
            use_ai=get_settings().use_llm_drafting,
        )
    except pio_fix.FixRefused as refused:
        raise HTTPException(refused.status, refused.message) from None
