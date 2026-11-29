from typing import Annotated, Literal

from pydantic import Field

from app.schemas.base import ApiModel

# Mirrors DraftReview in src/types.ts. Change both together.


# The ids of app.services.pio_review.CHECKS, in order (a test keeps the two the same).
CheckId = Literal[
    "RTI_ACT", "NUMBERED", "PORTAL_LIMIT", "PERIOD", "PLACE", "TRANSFER", "NO_BLANKS", "ASKS_FOR_RECORDS",
    "SPECIFIC", "NO_PERSONAL_INFO",
]
# How a failed check can be fixed with one button: at once, with one detail from the citizen,
# or with wording from the AI that the citizen sees before it is applied.
FixKind = Literal["instant", "detail", "ai"]


class ReviewBody(ApiModel):
    draft_text: str = Field(min_length=1, max_length=12000)


class PointNote(ApiModel):
    point: int  # the numbered request it is about
    officer_says: str


class ReviewCheck(ApiModel):
    id: str  # a key of app.services.pio_review.CHECKS
    label: str
    passed: bool
    why: str | None = None  # only when it failed
    section: str | None = None  # the provision behind it, when there is one
    fix: str | None = None  # only when it failed
    notes: list[PointNote] = []  # what the officer could say about particular points
    fix_kind: FixKind | None = None  # only when it failed and a button can fix it


class AiNote(ApiModel):
    """Something the AI, playing the officer, noticed about one point. Not part of the score."""

    point: int
    check_id: str  # the check it belongs with
    officer_says: str


class ImprovedDraft(ApiModel):
    text: str
    score: int  # its own score on the fixed checks
    fixed: list[str]  # ids of the checks it passes that the original failed


class DraftReview(ApiModel):
    score: int  # fixed checks passed: the same text always gets the same score
    out_of: int
    verdict: Literal["ready", "fix", "weak"]
    checks: list[ReviewCheck]  # from the fixed rules only: the score
    ai_notes: list[AiNote] = []
    improved: ImprovedDraft | None = None  # only when it passed every safety check
    ai_used: bool


class FixBody(ApiModel):
    draft_text: str = Field(min_length=1, max_length=12000)
    check_id: CheckId
    # The one detail a "detail" fix needs: a key of app.services.pio_fix.PERIODS, or the place.
    detail: str | None = Field(None, max_length=150)
    # Wordings the AI suggested before (app.services.pio_fix.wording), which the citizen asked
    # to replace.
    avoid: list[Annotated[str, Field(max_length=12000)]] = Field([], max_length=5)


class FixChange(ApiModel):
    """One changed stretch of the letter: lines taken out, lines put in (either may be none)."""

    before: str | None = None
    after: str | None = None


class AppliedFix(ApiModel):
    text: str  # the whole letter with the fix in it
    kind: FixKind
    summary: str  # what changed, in a sentence
    changes: list[FixChange]
    review: DraftReview  # the fixed letter's review, from the fixed rules only
