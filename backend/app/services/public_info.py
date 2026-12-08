"""Checks whether a request's record already appears in the registered corpus
(the RTI Act, Rules, CPWD manuals, PWD Delhi's own Section 4(1)(b) disclosure
page) instead of requiring the citizen to file for it.

Deliberately conservative: a false "already public" sends a citizen away with
nothing. Vector similarity alone proves a passage is about the same topic, not
that it contains the record, so only an exact keyword match (the same
full-text search used by app.services.retrieval, not the vector side of it)
marks a request public — and only when that passage can be traced back to a
registered source, so the citizen gets a real citation to check for
themselves. Anything else, including no match at all, is left for the citizen
to file.

A request about the status of an existing complaint (see
app.services.request_classifier) is a different question the static corpus
was never meant to answer, so it is checked instead against the live sources
in data/live_sources.csv, fetched fresh through app.services.live_fetch. See
data/live_sources.md for which pages were checked and why only the PGC cause
list was registered — it covers only grievances that reached the Commission,
so "not found" there is not proof a complaint doesn't exist, only that this
one live source doesn't show it.

A records request (a work order, a tender) is checked first against the live
PWD Delhi Work Report feed (app.services.pwd_road_projects) — the kind of
current, project-specific record the static corpus never held in the first
place — before falling back to the static corpus, which mostly answers
law-and-procedure questions instead. Which part of the feed is read follows
the request: "road" reads the road categories, "drain" the drainage ones, and
so on, every page of each.
"""

import logging
import re
from dataclasses import dataclass
from datetime import timedelta, timezone

from sqlalchemy.orm import Session

from app.db import get_engine
from app.models import Document, Passage, Source
from app.schemas import InformationRequest, PublicSource
from app.services import live_fetch, live_sources, pwd_road_projects
from app.services.request_classifier import is_status_request
from app.services.retrieval import build_tsquery, keyword_statement

logger = logging.getLogger(__name__)

# A status table's own row, not just any mention of the department elsewhere on the page
# (e.g. a menu or a footer) — live_sources.md: match on a table-row line, never anywhere else.
PWD_ROW_MARKER = "public works"

_STOPWORDS = {"the", "a", "an", "of", "for", "to", "in", "on", "at", "and", "is", "was", "are", "any"}


@dataclass(frozen=True)
class _PublicSourceRef:
    title: str
    url: str


def check_public_info(
    requests: list[InformationRequest], *, session: Session | None = None
) -> list[InformationRequest]:
    """Marks each request publicly_available (with its public_source) or not.

    Opens its own database session unless one is passed in.
    """
    if session is not None:
        return [_check_one(session, request) for request in requests]
    with Session(get_engine(), expire_on_commit=False) as own_session:
        return [_check_one(own_session, request) for request in requests]


def _check_one(session: Session, request: InformationRequest) -> InformationRequest:
    if is_status_request(request.title):
        source = _live_status_source()
    else:
        source = _live_road_project_source(request.title) or _matching_source(session, request.title)
    if source is None:
        return request.model_copy(update={"publicly_available": False, "public_source": None})
    return request.model_copy(
        update={
            "publicly_available": True,
            "public_source": PublicSource(title=source.title, url=source.url),
        }
    )


def _live_status_source() -> live_sources.LiveSource | None:
    """The first registered live source whose fetched text has a PWD row in it, if any.
    A fetch failure (timeout, site down, page changed) is skipped, not raised: one source
    being unreachable should not stop the citizen's request or crash the check."""
    for source in live_sources.load_live_sources():
        try:
            text = live_fetch.fetch_live_text(source.url)
        except live_fetch.LiveFetchError:
            logger.warning("Live source unreachable, skipping: %s", source.url, exc_info=True)
            continue
        if _has_pwd_row(text):
            return source
    return None


def _has_pwd_row(text: str) -> bool:
    return any(" | " in line and PWD_ROW_MARKER in line.lower() for line in text.splitlines())


def _live_road_project_source(title: str) -> _PublicSourceRef | None:
    """A live PWD Delhi project that matches the request, straight from the department's own
    Work Report feed (app.services.pwd_road_projects) -- not pre-ingested, asked fresh every
    time (bar a few minutes of memory). Only the categories the request is about are read, all
    their pages. A fetch failure is skipped, not raised, same as the status check above.

    A project matches when its name mentions every significant word of the request title, or
    when the request asks for a contract-type record (work order, contract, tender...) for a
    stretch of road and the project's name names every road of that stretch (_road_names).
    The second rule is what lets a normally worded request ("Copy of work order ... for New
    Rohtak Road from Military Road to Rani Jhansi Road near Karol Bagh") match: its "copy",
    "order", "Karol Bagh" are never in a project name. It is limited to contract-type records
    because that is what a project entry actually shows (contractor, sanction, dates) -- not an
    inspection report or a bill. Of several matches the shortest name wins: a project for this
    one stretch rather than a contract that lists it among a dozen roads."""
    words = _title_words(title)
    if not words:
        return None
    roads = _road_names(title) if _CONTRACT_RECORD.search(title) else []
    try:
        projects = pwd_road_projects.fetch_projects_for(title)
    except pwd_road_projects.RoadProjectsFetchError:
        logger.warning("PWD projects feed unreachable, skipping", exc_info=True)
        return None
    matches = [
        project
        for project in projects
        if words <= _title_words(project.searchable_text)
        or (len(roads) >= 2 and all(_has_phrase(project.name, road) for road in roads))
    ]
    if not matches:
        return None
    project = min(matches, key=lambda project: len(project.name))
    # project.url (the API record) looks more specific but the site refuses direct browser
    # navigation to it ("Direct browser access to API endpoints is not allowed") -- confirmed
    # by hand, not assumed. The link goes to the real, browsable search page instead; its own
    # "Project ID / Name" search box (and the API behind it) finds this project by project_id,
    # confirmed by hand -- so a citizen who pastes it in gets back exactly this one record,
    # proof the citation is real without needing a clickable deep link.
    label = project.name if len(project.name) <= 80 else project.name[:77] + "..."
    return _PublicSourceRef(
        title=f"PWD Delhi Work Report ({_freshness(project)}), Project ID {project.project_id}: {label}",
        url=pwd_road_projects.SOURCE_PAGE_URL,
    )


_IST = timezone(timedelta(hours=5, minutes=30))


def _freshness(project: pwd_road_projects.RoadProject) -> str:
    """"live", or -- when the site was down and a stored copy answered -- when that copy was
    taken, so the citizen knows to re-check it rather than take it as today's state."""
    if project.as_of is None:
        return "live"
    return f"site unreachable; stored copy of {project.as_of.astimezone(_IST):%d %b %Y, %H:%M} IST"


# The records a PWD project entry actually shows: who got the work, for how much, when.
_CONTRACT_RECORD = re.compile(
    r"\bwork\s*orders?\b|\bcontracts?\b|\bcontractors?\b|\btenders?\b|\bsanction|\bestimates?\b"
    r"|\bresurfac",
    re.IGNORECASE,
)
# A named road: one to four capitalised words, then Road/Marg/Lane/Street ("New Rohtak Road",
# "Rani Jhansi Road", "D.B. Gupta Road"). Case-sensitive on purpose: "the road" is not a name.
_ROAD_NAME = re.compile(r"\b(?:[A-Z][A-Za-z.]*\s+){1,4}(?:Road|Marg|Lane|Street)\b")


def _road_names(title: str) -> list[str]:
    return [_normalise(name) for name in _ROAD_NAME.findall(title)]


def _has_phrase(text: str, phrase: str) -> bool:
    return f" {phrase} " in f" {_normalise(text)} "


def _normalise(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _title_words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if word not in _STOPWORDS and len(word) > 2}


def _matching_source(session: Session, title: str) -> Source | None:
    tsquery = build_tsquery(title)
    if not tsquery:
        return None
    passage_id = session.scalars(keyword_statement(tsquery, limit=1)).first()
    if passage_id is None:
        return None
    passage = session.get(Passage, passage_id)
    if passage is None:
        return None
    document = session.get(Document, passage.document_id)
    if document is None or document.source_id is None:
        return None
    return session.get(Source, document.source_id)
