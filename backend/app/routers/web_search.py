from fastapi import APIRouter, HTTPException

from app.schemas import WebLead, WebSearchBody, WebSearchResult
from app.services import web_search

router = APIRouter(tags=["web-search"])


@router.post("/web-search", response_model=WebSearchResult)
def search_official_websites(body: WebSearchBody) -> WebSearchResult:
    """Pages on gov.in / nic.in sites that may hold this record: leads for the citizen to open
    and check, never a verdict (see app.services.web_search)."""
    try:
        outcome = web_search.search_official(body.title, body.authority)
    except web_search.WebSearchUnavailable as error:
        raise HTTPException(503, str(error)) from error
    return WebSearchResult(
        leads=[WebLead(title=lead.title, url=lead.url, snippet=lead.snippet) for lead in outcome.leads],
        searched_at=outcome.searched_at,
        from_cache=outcome.from_cache,
    )
