import json
import urllib.error
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import WebSearchCache
from app.services import web_search


class FakeResponse:
    def __init__(self, payload: dict):
        self._payload = json.dumps(payload).encode()

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeTavily:
    def __init__(self, results=None, error: Exception | None = None):
        self.results = results or []
        self.error = error
        self.bodies: list[dict] = []
        self.headers: list[dict] = []

    def __call__(self, request, timeout=None):
        self.bodies.append(json.loads(request.data))
        self.headers.append(dict(request.header_items()))
        if self.error:
            raise self.error
        return FakeResponse({"results": self.results})


def result(url, title="A page", content="Some text"):
    return {"url": url, "title": title, "content": content, "score": 0.5}


@pytest.fixture(autouse=True)
def _no_searches_counted_yet():
    web_search.reset_search_count()
    yield
    web_search.reset_search_count()


@pytest.fixture
def tavily(monkeypatch, db_engine):
    monkeypatch.setattr(get_settings(), "tavily_api_key", "tvly-test")
    fake = FakeTavily()
    monkeypatch.setattr(web_search.urllib.request, "urlopen", fake)
    return fake


@pytest.mark.parametrize(
    "url, official",
    [
        ("https://pwddelhi.gov.in/page", True),
        ("https://www.pwddelhi.gov.in/a/b.pdf", True),
        ("https://delhi.nic.in/x", True),
        ("https://gov.in/", True),
        ("https://notgov.in/", False),
        ("https://gov.in.example.com/", False),
        ("https://lawnotify.in/pwd", False),
        ("ftp://pwddelhi.gov.in/file", False),
        ("not a url", False),
    ],
)
def test_only_gov_in_and_nic_in_hosts_are_official(url, official):
    assert web_search.is_official(url) is official


def test_a_search_asks_tavily_for_official_sites_and_keeps_only_official_pages(tavily):
    tavily.results = [
        result("https://pwddelhi.gov.in/project-work-report", "PWD Work Report", "x " * 400),
        result("https://lawnotify.in/pwd-order"),  # not official: dropped even if the API sends it
        result("https://delhi.nic.in/rti"),
        result("https://pwddelhi.gov.in/project-work-report"),  # the same page again
    ]

    outcome = web_search.search_official("Work order for New Rohtak Road", "PWD")

    body = tavily.bodies[0]
    assert body["include_domains"] == ["gov.in", "nic.in"] and body["search_depth"] == "basic"
    assert body["query"] == "Work order for New Rohtak Road PWD"
    assert tavily.headers[0]["Authorization"] == "Bearer tvly-test"
    assert [lead.url for lead in outcome.leads] == ["https://pwddelhi.gov.in/project-work-report", "https://delhi.nic.in/rti"]
    assert len(outcome.leads[0].snippet) <= web_search.SNIPPET_CHARS
    assert outcome.from_cache is False


def test_the_same_request_searched_again_comes_from_the_cache(tavily):
    tavily.results = [result("https://delhi.nic.in/rti")]

    web_search.search_official("Work order for New Rohtak Road", "PWD")
    again = web_search.search_official("work order for new rohtak road,  PWD")

    assert len(tavily.bodies) == 1
    assert again.from_cache is True and [lead.url for lead in again.leads] == ["https://delhi.nic.in/rti"]


def test_a_cached_search_older_than_a_week_is_searched_again(tavily, db_engine):
    tavily.results = [result("https://delhi.nic.in/rti")]
    web_search.search_official("Work order", "PWD")
    with Session(db_engine) as session:
        row = session.query(WebSearchCache).one()
        row.searched_at = datetime.now(UTC) - timedelta(days=web_search.CACHE_DAYS + 1)
        session.commit()

    outcome = web_search.search_official("Work order", "PWD")

    assert len(tavily.bodies) == 2 and outcome.from_cache is False


def test_no_key_means_web_search_is_unavailable(monkeypatch, db_engine):
    with pytest.raises(web_search.WebSearchUnavailable, match="not set up"):
        web_search.search_official("Work order", "PWD")


@pytest.mark.parametrize("code, message", [(432, "limit"), (429, "limit"), (401, "did not answer"), (500, "did not answer")])
def test_a_tavily_error_becomes_a_readable_reason(tavily, code, message):
    tavily.error = urllib.error.HTTPError(web_search.SEARCH_URL, code, "error", {}, None)

    with pytest.raises(web_search.WebSearchUnavailable, match=message):
        web_search.search_official("Work order", "PWD")


def test_a_failed_search_is_not_cached(tavily):
    tavily.error = urllib.error.URLError("down")
    with pytest.raises(web_search.WebSearchUnavailable):
        web_search.search_official("Work order", "PWD")

    tavily.error = None
    tavily.results = [result("https://delhi.nic.in/rti")]
    assert web_search.search_official("Work order", "PWD").from_cache is False


def test_the_endpoint_returns_leads_in_camel_case(client, tavily):
    tavily.results = [result("https://delhi.nic.in/rti", "RTI page", "Section 4 disclosures")]

    response = client.post("/web-search", json={"title": "Section 4 disclosures of PWD", "authority": "PWD"})

    assert response.status_code == 200
    data = response.json()
    assert data["leads"] == [{"title": "RTI page", "url": "https://delhi.nic.in/rti", "snippet": "Section 4 disclosures"}]
    assert data["fromCache"] is False and "searchedAt" in data


def test_the_endpoint_answers_503_with_the_reason_when_search_is_not_set_up(client):
    response = client.post("/web-search", json={"title": "Section 4 disclosures of PWD"})

    assert response.status_code == 503
    assert "not set up" in response.json()["detail"]


def test_fresh_searches_are_capped_per_hour_but_cached_answers_are_not(tavily, monkeypatch):
    monkeypatch.setattr(web_search, "MAX_SEARCHES_PER_HOUR", 2)
    tavily.results = [result("https://delhi.nic.in/rti")]
    web_search.search_official("first request")
    web_search.search_official("second request")

    with pytest.raises(web_search.WebSearchUnavailable, match="limit"):
        web_search.search_official("third request")
    assert web_search.search_official("first request").from_cache is True  # still answers
    assert len(tavily.bodies) == 2


def test_the_cap_frees_up_after_an_hour(tavily, monkeypatch):
    monkeypatch.setattr(web_search, "MAX_SEARCHES_PER_HOUR", 1)
    clock = [1000.0]
    monkeypatch.setattr(web_search.time, "monotonic", lambda: clock[0])
    web_search.search_official("first request")

    clock[0] += 3601
    assert web_search.search_official("second request").from_cache is False


def test_a_request_title_up_to_a_requests_own_limit_can_be_searched(client, tavily):
    response = client.post("/web-search", json={"title": "x " * 450})

    assert response.status_code == 200
