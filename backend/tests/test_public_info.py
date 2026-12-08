import pytest
from corpus_support import add_source, database_session, make_pdf, sqlite_engine
from sqlalchemy import select

from app.models import Document, Passage, Source
from app.schemas import InformationRequest
from app.services import live_fetch, public_info, pwd_road_projects
from app.services.live_sources import LiveSource
from app.services.pwd_road_projects import RoadProject
from app.services.pwd_road_projects import fetch_projects_for as REAL_FETCH_PROJECTS_FOR


@pytest.fixture(autouse=True)
def _no_live_road_projects_by_default(monkeypatch):
    """Every test below exercises other logic; without this, each one would make a real
    network call to the live PWD road-projects feed. Tests that specifically cover that
    path override this stub themselves."""

    def unreachable(text):
        raise public_info.pwd_road_projects.RoadProjectsFetchError("not called in this test")

    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", unreachable)


@pytest.fixture(autouse=True)
def _no_real_database(monkeypatch):
    """Tests that call check_public_info without a session make it open its own. Point that at
    an empty in-memory database, so they neither need DATABASE_URL (CI has no .env) nor read
    the developer's real corpus."""
    with sqlite_engine() as engine:
        monkeypatch.setattr(public_info, "get_engine", lambda: engine)
        yield

REQUEST = InformationRequest(
    id="RQ-001",
    category="Fee",
    title="What is the prescribed RTI application fee for Govt of NCT of Delhi",
    authority="PWD",
    period="Last 1 year",
    quality="good",
)

STATUS_REQUEST = InformationRequest(
    id="RQ-002",
    category="Status",
    title="Current status of my complaint about this pothole",
    authority="PWD",
    period="Last 1 year",
    quality="good",
)

PGC_SOURCE = LiveSource(
    title="PGC Cause List",
    url="https://pgc.delhi.gov.in/pgc-cause-list-annexure-2",
    publishes="x",
    update_frequency="x",
    limits="x",
    verified_at="2026-01-01T00:00:00Z",
)


def stub_keyword_statement(monkeypatch, passage_ids_by_tsquery: dict[str, list]):
    """Replaces the real (PostgreSQL-only) keyword_statement with a SQLite-compatible one,
    so the glue logic in public_info.py (not the search SQL itself) is tested here."""

    def fake(tsquery, limit):
        return select(Passage.id).where(Passage.id.in_(passage_ids_by_tsquery.get(tsquery, [])))

    monkeypatch.setattr(public_info, "keyword_statement", fake)


# --- glue logic, on SQLite (the real search SQL is tested against PostgreSQL below) -----------


def test_a_keyword_match_is_marked_public_with_its_source(monkeypatch, tmp_path):
    with database_session("sqlite") as session:
        source = add_source(session, tmp_path, "rules.pdf", make_pdf([["x"]]), title="RTI Rules, 2012")
        document = Document(source_id=source.id, kind="corpus", filename="rules.pdf", page_count=1)
        session.add(document)
        session.flush()
        passage = Passage(document_id=document.id, page=1, paragraph=1, text="The fee is Rs. 10/-")
        session.add(passage)
        session.commit()

        tsquery = public_info.build_tsquery(REQUEST.title)
        stub_keyword_statement(monkeypatch, {tsquery: [passage.id]})

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.publicly_available is True
        assert result.public_source.title == "RTI Rules, 2012"
        assert result.public_source.url == source.url


def test_no_keyword_match_leaves_the_request_unmarked(monkeypatch):
    with database_session("sqlite") as session:
        stub_keyword_statement(monkeypatch, {})

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.publicly_available is False
        assert result.public_source is None


def test_a_title_with_no_words_is_never_marked_public(monkeypatch):
    with database_session("sqlite") as session:
        # Any match at all would be wrong here, so the stub must never even be asked.
        def refuse(tsquery, limit):
            raise AssertionError("searched for a title with no words")

        monkeypatch.setattr(public_info, "keyword_statement", refuse)

        blank = REQUEST.model_copy(update={"title": "???"})
        result = public_info.check_public_info([blank], session=session)[0]

        assert result.publicly_available is False


def test_a_passage_with_no_traceable_source_is_not_marked_public(monkeypatch):
    """A document with no source_id (e.g. an uploaded RTI reply, not corpus) must never be
    cited as a "public source" even if it somehow matched."""
    with database_session("sqlite") as session:
        document = Document(source_id=None, kind="response", filename="reply.pdf", page_count=1)
        session.add(document)
        session.flush()
        passage = Passage(document_id=document.id, page=1, paragraph=1, text="unrelated")
        session.add(passage)
        session.commit()

        tsquery = public_info.build_tsquery(REQUEST.title)
        stub_keyword_statement(monkeypatch, {tsquery: [passage.id]})

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.publicly_available is False
        assert result.public_source is None


def test_requests_without_a_match_keep_their_other_fields(monkeypatch):
    with database_session("sqlite") as session:
        stub_keyword_statement(monkeypatch, {})

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.id == REQUEST.id
        assert result.title == REQUEST.title


# --- status requests: checked live against data/live_sources.csv, not the static corpus -------


def test_a_status_request_with_a_pwd_row_in_the_live_source_is_marked_public(monkeypatch):
    monkeypatch.setattr(public_info.live_sources, "load_live_sources", lambda: [PGC_SOURCE])
    monkeypatch.setattr(
        public_info.live_fetch, "fetch_live_text", lambda url: "Diary No | Public Works | Disposed of"
    )

    result = public_info.check_public_info([STATUS_REQUEST])[0]

    assert result.publicly_available is True
    assert result.public_source.title == "PGC Cause List"
    assert result.public_source.url == PGC_SOURCE.url


def test_a_status_request_with_no_pwd_row_is_left_unmarked(monkeypatch):
    monkeypatch.setattr(public_info.live_sources, "load_live_sources", lambda: [PGC_SOURCE])
    monkeypatch.setattr(public_info.live_fetch, "fetch_live_text", lambda url: "Diary No | Health | Disposed of")

    result = public_info.check_public_info([STATUS_REQUEST])[0]

    assert result.publicly_available is False
    assert result.public_source is None


def test_a_pwd_mention_outside_a_table_row_does_not_count(monkeypatch):
    """live_sources.md: match on a table-row line, never anywhere else on the page (e.g. a
    menu that happens to say "Public Works Department" is not evidence of a live case)."""
    monkeypatch.setattr(public_info.live_sources, "load_live_sources", lambda: [PGC_SOURCE])
    monkeypatch.setattr(
        public_info.live_fetch, "fetch_live_text", lambda url: "Public Works Department\nDiary No | Health | Pending"
    )

    result = public_info.check_public_info([STATUS_REQUEST])[0]

    assert result.publicly_available is False


def test_an_unreachable_live_source_is_skipped_not_raised(monkeypatch):
    def raise_fetch_error(url):
        raise live_fetch.LiveFetchError(url, "timed out")

    monkeypatch.setattr(public_info.live_sources, "load_live_sources", lambda: [PGC_SOURCE])
    monkeypatch.setattr(public_info.live_fetch, "fetch_live_text", raise_fetch_error)

    result = public_info.check_public_info([STATUS_REQUEST])[0]

    assert result.publicly_available is False
    assert result.public_source is None


def test_a_status_request_checks_the_next_source_after_one_fails(monkeypatch):
    other_source = LiveSource(
        title="Other",
        url="https://example.gov.in/other",
        publishes="x",
        update_frequency="x",
        limits="x",
        verified_at="2026-01-01T00:00:00Z",
    )

    def fetch(url):
        if url == PGC_SOURCE.url:
            raise live_fetch.LiveFetchError(url, "timed out")
        return "Diary No | Public Works | Disposed of"

    monkeypatch.setattr(public_info.live_sources, "load_live_sources", lambda: [PGC_SOURCE, other_source])
    monkeypatch.setattr(public_info.live_fetch, "fetch_live_text", fetch)

    result = public_info.check_public_info([STATUS_REQUEST])[0]

    assert result.publicly_available is True
    assert result.public_source.title == "Other"


def test_a_status_request_never_queries_the_static_corpus(monkeypatch):
    def refuse(tsquery, limit):
        raise AssertionError("a status request must not fall back to the static corpus")

    monkeypatch.setattr(public_info, "keyword_statement", refuse)
    monkeypatch.setattr(public_info.live_sources, "load_live_sources", lambda: [])

    with database_session("sqlite") as session:
        result = public_info.check_public_info([STATUS_REQUEST], session=session)[0]

    assert result.publicly_available is False


# --- records requests: checked live against the PWD Work Report feed, before the corpus --------


def test_a_records_request_matching_a_live_project_is_marked_public(monkeypatch):
    project = RoadProject(
        id=138317,
        project_id="PWD-138317",
        name=(
            "A/R & M/O to various roads under PWD Division South East Road-2 during 2026-27 "
            "(SH: Providing manholes and bellmouths on Guru Ravidass Road of Sub Division 24 "
            "under South East Road-2)."
        ),
        status="working",
        tender_status="awarded",
    )
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", lambda text: [project])

    request = REQUEST.model_copy(update={"title": "Manholes on Guru Ravidass Road"})
    result = public_info.check_public_info([request])[0]

    assert result.publicly_available is True
    # The API record itself refuses direct browser navigation, so the link goes to the real,
    # browsable search page; the project ID is quoted so a citizen can paste it into that
    # page's own search box and get back exactly this record.
    assert result.public_source.url == public_info.pwd_road_projects.SOURCE_PAGE_URL
    assert "Project ID PWD-138317" in result.public_source.title


def test_a_request_is_checked_against_the_categories_it_is_about(monkeypatch):
    asked = []

    def fake_category(category_id):
        asked.append(category_id)
        return []

    # The autouse stub replaced fetch_projects_for; put the real one back to see which
    # categories it asks for.
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", REAL_FETCH_PROJECTS_FOR)
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_category_projects", fake_category)

    request = REQUEST.model_copy(update={"title": "Work order for desilting of the drain near Vikas Marg"})
    public_info._live_road_project_source(request.title)

    assert pwd_road_projects.DESILTING in asked  # drain
    assert pwd_road_projects.ROAD in asked  # Vikas Marg
    assert len(asked) == len(set(asked))


def test_a_project_in_a_non_road_category_can_match(monkeypatch):
    streetlights = RoadProject(
        id=9,
        project_id="PWD-9",
        name="Annual maintenance of streetlights and high masts on Ring Road",
        status="working",
        tender_status="awarded",
    )
    monkeypatch.setattr(
        public_info.pwd_road_projects, "fetch_projects_for", lambda text: [streetlights]
    )

    request = REQUEST.model_copy(update={"title": "Maintenance of streetlights on Ring Road"})
    result = public_info.check_public_info([request])[0]

    assert result.publicly_available is True
    assert "PWD-9" in result.public_source.title


MULTI_ROAD_CONTRACT = RoadProject(
    id=2,
    project_id="PWD-2026-0131",
    name=(
        "Resurfacing of Arya Samaj Road (from Saraswati Marg to Road No. 3), D.B. Gupta Road "
        "(from Military Road to Kalka Das Chowk), New Rohtak Road (from Military Road to Rani "
        "Jhansi Road), Pyarelal Road (From Faiz road to Military Road) and Rani Jhansi Road, dg 2025-26."
    ),
    status="ongoing",
    tender_status="awarded",
)
ONE_STRETCH = RoadProject(
    id=3,
    project_id="PWD-2025-0023",
    name="Resurfacing of New Rohtak Road (from Military Road to Rani Jhansi Road) under Sub Division - 1, dg 2025-26.",
    status="ongoing",
    tender_status="awarded",
)
WORDED_LIKE_THE_APP = (
    "Copy of work order and contract details for resurfacing works on New Rohtak Road "
    "from Military Road to Rani Jhansi Road near Karol Bagh"
)


def test_a_contract_request_for_a_named_stretch_matches_the_most_specific_project(monkeypatch):
    # The app's own wording has words no project name holds ("copy", "order", "Karol Bagh"),
    # so the every-word rule misses it; the road names of the stretch still find it, and of
    # the two projects that name them, the one for just this stretch wins.
    monkeypatch.setattr(
        public_info.pwd_road_projects, "fetch_projects_for", lambda text: [MULTI_ROAD_CONTRACT, ONE_STRETCH]
    )

    request = REQUEST.model_copy(update={"title": WORDED_LIKE_THE_APP})
    result = public_info.check_public_info([request])[0]

    assert result.publicly_available is True
    assert "Project ID PWD-2025-0023" in result.public_source.title


def test_an_inspection_report_is_not_matched_by_road_names_alone(monkeypatch):
    # A project entry shows the contract, not an inspection report, so naming the same
    # stretch is not enough for a record the project entry does not hold.
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", lambda text: [ONE_STRETCH])

    request = REQUEST.model_copy(
        update={
            "title": "Copy of inspection report on the condition of New Rohtak Road from Military Road "
            "to Rani Jhansi Road near Karol Bagh"
        }
    )
    with database_session("sqlite") as session:
        stub_keyword_statement(monkeypatch, {})
        result = public_info.check_public_info([request], session=session)[0]

    assert result.publicly_available is False


def test_one_road_name_alone_is_not_enough(monkeypatch):
    # "New Rohtak Road" alone is in dozens of projects; only a stretch (two or more road
    # names) is specific enough to call one of them the record asked for.
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", lambda text: [ONE_STRETCH])

    request = REQUEST.model_copy(update={"title": "Copy of the work order for repairs on New Rohtak Road near Karol Bagh"})
    with database_session("sqlite") as session:
        stub_keyword_statement(monkeypatch, {})
        result = public_info.check_public_info([request], session=session)[0]

    assert result.publicly_available is False


def test_a_records_request_not_in_the_live_feed_falls_back_to_the_corpus(monkeypatch):
    project = RoadProject(
        id=1, project_id="PWD-1", name="Guru Ravidass Road works", status="working", tender_status="awarded"
    )
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", lambda text: [project])
    with database_session("sqlite") as session:
        stub_keyword_statement(monkeypatch, {})

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.publicly_available is False


def test_an_unreachable_road_projects_feed_falls_back_to_the_corpus(monkeypatch):
    with database_session("sqlite") as session:
        stub_keyword_statement(monkeypatch, {})
        # _no_live_road_projects_by_default already makes the feed raise; this just
        # documents that the fallback still runs rather than crashing the request.

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.publicly_available is False


# --- the real search, on PostgreSQL -------------------------------------------------------------


def test_an_exact_match_in_the_corpus_is_found_on_a_real_database(tmp_path):
    with database_session("postgres") as session:
        source = add_source(session, tmp_path, "rules.pdf", make_pdf([["x"]]), title="RTI Rules, 2012")
        document = Document(source_id=source.id, kind="corpus", filename="rules.pdf", page_count=1)
        session.add(document)
        session.flush()
        session.add(
            Passage(
                document_id=document.id,
                page=1,
                paragraph=1,
                # build_tsquery ANDs every word of the request title, so a real match needs all
                # of them present, not just the general topic -- this is the strict behavior the
                # conservative design intends, not something to work around.
                text="The prescribed RTI application fee for Govt of NCT of Delhi is Rs. 10/-.",
            )
        )
        session.commit()

        result = public_info.check_public_info([REQUEST], session=session)[0]

        assert result.publicly_available is True
        assert result.public_source.title == "RTI Rules, 2012"


def test_a_citizen_specific_record_is_not_falsely_marked_public_on_a_real_database(tmp_path):
    """The corpus holds procedure and law, never a specific citizen's case record, so a
    request for one must come back unmarked almost always -- this is the safe default, not
    a bug: it means the citizen still files the RTI instead of being wrongly told not to."""
    with database_session("postgres") as session:
        source = add_source(session, tmp_path, "rules.pdf", make_pdf([["x"]]), title="RTI Rules, 2012")
        document = Document(source_id=source.id, kind="corpus", filename="rules.pdf", page_count=1)
        session.add(document)
        session.flush()
        session.add(
            Passage(document_id=document.id, page=1, paragraph=1, text="Non-BPL applicants must pay a fee.")
        )
        session.commit()

        specific_request = REQUEST.model_copy(
            update={"title": "Copy of the work order sanctioning repair of the road outside my house"}
        )
        result = public_info.check_public_info([specific_request], session=session)[0]

        assert result.publicly_available is False


def test_a_match_from_a_stored_copy_says_so_and_when_it_was_taken(monkeypatch):
    from datetime import UTC, datetime

    project = RoadProject(
        id=1,
        project_id="PWD-2025-0023",
        name="Resurfacing of New Rohtak Road",
        status="ongoing",
        tender_status="awarded",
        as_of=datetime(2026, 12, 8, 5, 0, tzinfo=UTC),
    )
    monkeypatch.setattr(public_info.pwd_road_projects, "fetch_projects_for", lambda text: [project])

    request = REQUEST.model_copy(update={"title": "Resurfacing of New Rohtak Road"})
    result = public_info.check_public_info([request])[0]

    assert result.publicly_available is True
    assert "stored copy of 08 Dec 2026, 10:30 IST" in result.public_source.title
    assert "Project ID PWD-2025-0023" in result.public_source.title
