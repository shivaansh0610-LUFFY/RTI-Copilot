from datetime import datetime

from pydantic import Field

from app.schemas.base import ApiModel


class WebSearchBody(ApiModel):
    title: str = Field(min_length=3, max_length=1000)  # as InformationRequest.title
    authority: str = Field(default="", max_length=200)


class WebLead(ApiModel):
    """A page on an official government site that may hold the record. Only a lead: nobody has
    checked that it does, so it never marks a request public."""

    title: str
    url: str
    snippet: str


class WebSearchResult(ApiModel):
    leads: list[WebLead]
    searched_at: datetime
    from_cache: bool
