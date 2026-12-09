"""Searches official government websites for a request the other checks found nothing for, when
the citizen asks to (a button, never automatic): app.services.public_info only says "already
public" for a record it can trace to a registered source, and most records are not in one.

Through Tavily's search API (https://docs.tavily.com), restricted to gov.in and nic.in sites --
and every result's address is checked again here, so a page from any other site never reaches
the citizen whatever the API returns. Groq's built-in browser search was tried first and
dropped (8 Dec 2026): one search took 27 s, used most of the free daily token allowance the
drafting itself runs on, answered wrongly that PWD Delhi publishes no Section 4(1)(b)
disclosure, and gave site names instead of page addresses.

What comes back is a lead, never a verdict: a page on an official site whose text matched the
request. Nobody has checked the page holds the record, so a lead never marks a request public;
the citizen opens it and decides.

Each search is kept for CACHE_DAYS in the database (app.models.WebSearchCache), so the same
request searched again costs no search credit (the free plan has 1,000 a month) and answers at
once. Saving and reading that copy never raise -- a database problem just means a fresh search.
"""

import hashlib
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import db
from app.config import get_settings
from app.models import WebSearchCache

logger = logging.getLogger(__name__)

SEARCH_URL = "https://api.tavily.com/search"
OFFICIAL_DOMAINS = ("gov.in", "nic.in")
MAX_LEADS = 5
MAX_QUERY_CHARS = 380  # Tavily's queries are meant to be short; a long request title is cut
SNIPPET_CHARS = 300
CACHE_DAYS = 7  # records change (a project finishes, a list is updated): a week, not forever
TIMEOUT_SECONDS = 15.0
# The endpoint needs no sign-in, so this caps the credits anyone can spend: at most this many
# fresh searches (not counting answers from the cache) in any hour, for the whole server. The
# wizard searches every request nothing else found on its own (up to ~5 per grievance), so 60
# an hour covers about a dozen new grievances, and is still far below a script draining the
# month's 1,000 in an afternoon.
MAX_SEARCHES_PER_HOUR = 60

_recent_searches: list[float] = []  # time.monotonic() of each fresh search in the last hour
_recent_lock = threading.Lock()


class WebSearchUnavailable(Exception):
    """The search could not be run. The message is safe to show the citizen."""


@dataclass(frozen=True)
class Lead:
    title: str
    url: str
    snippet: str


@dataclass(frozen=True)
class SearchOutcome:
    leads: list[Lead]
    searched_at: datetime
    from_cache: bool


def is_official(url: str) -> bool:
    """An https/http page on a gov.in or nic.in host (the domain itself or any subdomain)."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme in ("http", "https") and any(
        host == domain or host.endswith("." + domain) for domain in OFFICIAL_DOMAINS
    )


def build_query(title: str, authority: str = "") -> str:
    query = " ".join(f"{title} {authority}".split())
    return query[:MAX_QUERY_CHARS]


def search_official(title: str, authority: str = "") -> SearchOutcome:
    query = build_query(title, authority)
    key = _query_key(query)
    cached = _load(key)
    if cached is not None:
        return cached
    _take_search_slot()
    leads = _search(query)
    searched_at = datetime.now(UTC)
    _save(key, query, leads, searched_at)
    return SearchOutcome(leads=leads, searched_at=searched_at, from_cache=False)


def _search(query: str) -> list[Lead]:
    api_key = get_settings().tavily_api_key
    if not api_key:
        raise WebSearchUnavailable("Web search is not set up on this server.")
    body = {
        "query": query,
        "search_depth": "basic",  # 1 credit; "advanced" costs 2
        "max_results": 10,  # more than MAX_LEADS, as some may be dropped below
        "include_domains": list(OFFICIAL_DOMAINS),
        "country": "india",
    }
    request = urllib.request.Request(
        SEARCH_URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as error:
        logger.warning("Tavily search failed with HTTP %s", error.code)
        if error.code in (429, 432, 433):
            raise WebSearchUnavailable("The web search limit has been reached. Please try again later.") from error
        raise WebSearchUnavailable("The web search service did not answer. Please try again.") from error
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        logger.warning("Tavily search failed", exc_info=True)
        raise WebSearchUnavailable("The web search service did not answer. Please try again.") from error

    results = payload.get("results") if isinstance(payload, dict) else None
    leads: list[Lead] = []
    seen: set[str] = set()
    for result in results if isinstance(results, list) else []:
        if not isinstance(result, dict):
            continue
        url = str(result.get("url") or "").strip()
        if not is_official(url) or url in seen:
            continue
        seen.add(url)
        title = " ".join(str(result.get("title") or "").split()) or urlsplit(url).hostname or url
        snippet = " ".join(str(result.get("content") or "").split())
        if len(snippet) > SNIPPET_CHARS:
            snippet = snippet[: SNIPPET_CHARS - 3].rstrip() + "..."
        leads.append(Lead(title=title, url=url, snippet=snippet))
        if len(leads) == MAX_LEADS:
            break
    return leads


def _take_search_slot() -> None:
    now = time.monotonic()
    with _recent_lock:
        _recent_searches[:] = [t for t in _recent_searches if now - t < 3600]
        if len(_recent_searches) >= MAX_SEARCHES_PER_HOUR:
            raise WebSearchUnavailable("The web search limit has been reached. Please try again later.")
        _recent_searches.append(now)


def reset_search_count() -> None:
    with _recent_lock:
        _recent_searches.clear()


def _query_key(query: str) -> str:
    normalised = " ".join(re.findall(r"[a-z0-9]+", query.lower()))
    return hashlib.sha256(normalised.encode()).hexdigest()


def _load(key: str) -> SearchOutcome | None:
    try:
        with Session(db.get_engine()) as session:
            row = session.scalars(select(WebSearchCache).where(WebSearchCache.query_key == key)).first()
            if row is None:
                return None
            searched_at = row.searched_at
            if searched_at.tzinfo is None:  # SQLite (the tests) drops the zone; it was stored as UTC
                searched_at = searched_at.replace(tzinfo=UTC)
            if datetime.now(UTC) - searched_at > timedelta(days=CACHE_DAYS):
                return None
            leads = [Lead(title=str(lead["title"]), url=str(lead["url"]), snippet=str(lead["snippet"])) for lead in row.leads]
            return SearchOutcome(leads=leads, searched_at=searched_at, from_cache=True)
    except Exception:
        logger.warning("Could not read the web search cache", exc_info=True)
        return None


def _save(key: str, query: str, leads: list[Lead], searched_at: datetime) -> None:
    rows = [{"title": lead.title, "url": lead.url, "snippet": lead.snippet} for lead in leads]
    try:
        with Session(db.get_engine()) as session:
            row = session.scalars(select(WebSearchCache).where(WebSearchCache.query_key == key)).first()
            if row is None:
                session.add(WebSearchCache(query_key=key, query=query, searched_at=searched_at, leads=rows))
            else:
                row.query, row.searched_at, row.leads = query, searched_at, rows
            session.commit()
    except Exception:
        logger.warning("Could not store a web search in the cache", exc_info=True)
