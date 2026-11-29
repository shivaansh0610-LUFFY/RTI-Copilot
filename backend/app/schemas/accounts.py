from datetime import date
from typing import Any

from pydantic import AwareDatetime, Field

from app.schemas.base import ApiModel
from app.schemas.requests import InformationRequest
from app.schemas.responses import ResponseAnalysis

# SavedReply and SavedRtiData mirror src/components/tracker/tracking.ts. Change both together.


class GoogleSignIn(ApiModel):
    # The ID token ("credential") Google's button hands the browser.
    credential: str = Field(min_length=1, max_length=8000)


class Account(ApiModel):
    name: str
    email: str


class SignedIn(ApiModel):
    token: str
    account: Account


class SavedReply(ResponseAnalysis):
    """The analysis of the PIO's reply, so its findings open again without uploading it."""

    file_name: str = Field(max_length=300)
    analysed_at: AwareDatetime
    # True for a reply to an RTI not drafted here.
    direct: bool | None = None
    appeal_text: str | None = Field(default=None, max_length=20_000)


class SavedRtiData(ApiModel):
    key: str = Field(min_length=1, max_length=80)
    case_id: str | None = Field(default=None, max_length=80)
    title: str = Field(max_length=300)
    created_at: AwareDatetime
    updated_at: AwareDatetime
    requests: list[InformationRequest] = Field(max_length=60)
    draft_text: str = Field(max_length=20_000)
    filed_on: date | None = None
    registration_no: str | None = Field(default=None, max_length=100)
    reply: SavedReply | None = None


class SyncBody(ApiModel):
    """What changed in this browser since it last synced; both empty to only load the list."""

    # Checked one by one, so one entry the account cannot hold does not stop the others.
    upserts: list[dict[str, Any]] = Field(default=[], max_length=200)
    deletes: list[str] = Field(default=[], max_length=500)


class SyncResult(ApiModel):
    rtis: list[dict[str, Any]]  # every saved entry, newest draft first
    rejected: list[str] = []  # keys of the upserts that could not be saved
