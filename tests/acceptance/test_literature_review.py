"""Screening needs reasons, full-text notes need passages, citations are logged."""

import json

import pytest
from fastapi.testclient import TestClient

from dhra.discovery import Record, review
from dhra.discovery.citation_explorer import CitationError, explore
from dhra.discovery.saved import save
from dhra.discovery.search import Allowance
from dhra.rate_limit import RateLimiter
from dhra.repo import DHRARepo
from dhra.web.app import build_app


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path)
    r.record = Record.from_dict({"title": "On bridges", "authors": ["Kaya"], "year": 1999, "doi": "10.1234/abc"})
    save(r, r.record, actor="r")
    return r


def test_exclusion_needs_a_reason(repo):
    with pytest.raises(ValueError, match="reason"):
        review.screen(repo, repo.record.record_id, "exclude", actor="r")
    review.screen(repo, repo.record.record_id, "exclude", reason="not on Tokat", actor="r")
    assert "Reason: not on Tokat" in review.report_markdown(repo)


def test_full_text_notes_need_the_passage(repo):
    rid = repo.record.record_id
    with pytest.raises(ValueError, match="passage"):
        review.add_note(repo, rid, field="finding", text="repaired", basis="full_text", actor="r")
    item, rep = repo.ingest_text("The bridge was repaired in 1849.", source_id="s")
    review.add_note(repo, rid, field="finding", text="repaired", basis="full_text", locator=f"{item},{rep},0,10", actor="r")
    review.add_note(repo, rid, field="method", text="archival", basis="abstract", locator="ignored", actor="r")
    notes = review.review(repo)[1][0].notes
    assert notes[0].quote == "The bridge" and notes[1].locator == ""
    assert "The bridge" in review.matrix_csv(repo)


def test_web_review_flow(repo):
    client = TestClient(build_app(repo))
    rid = repo.record.record_id
    assert client.post("/review/screen", data={"record_id": rid, "decision": "exclude"}).status_code == 400
    assert client.post("/review/criteria", data={"text": "only primary studies"}, follow_redirects=False).status_code == 303
    assert "only primary studies" in client.get("/review").text and client.get("/review/report.md").status_code == 200
    assert "OpenAlex" in client.get("/citations").text


class Resp:
    status_code, content = 200, b"{}"

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


class Session:
    def __init__(self):
        self.filters = []

    def get(self, url, *, params, **kw):
        self.filters.append(params["filter"])
        wid = "W1" if params["filter"].startswith("doi:") else "W2"
        return Resp({"results": [{"id": f"https://openalex.org/{wid}", "title": wid, "publication_year": 2000}]})


def test_citation_exploration_follows_recorded_links(repo):
    session = Session()
    found = explore(repo, "https://doi.org/10.1234/ABC", "citations", session=session, allowance=Allowance(), limiter=RateLimiter())
    assert session.filters == ["doi:10.1234/abc", "cites:W1"] and [r.title for r in found.records] == ["W2"]
    assert sum(1 for e in repo.events.read_all() if e.get("tool") == "literature_search") == 2
    with pytest.raises(CitationError):
        explore(repo, "not a doi", "citations", session=session)


def test_new_citations_reach_updates_once(repo):
    from dhra.discovery.citation_explorer import check_new_citations
    from dhra.literature_watch import list_candidates

    review.screen(repo, repo.record.record_id, "include", reason="on topic", actor="r")
    kw = dict(session=Session(), allowance=Allowance(), limiter=RateLimiter())
    assert check_new_citations(repo, **kw) == (1, "")
    assert check_new_citations(repo, **kw) == (0, "")
    assert [c.title for c in list_candidates(repo)] == ["W2"]
    assert "Coverage of this reading list" in TestClient(build_app(repo)).get("/review").text


def test_planner_proposes_and_never_adds_publications(repo):
    from dhra.discovery.planner import PlannerError, propose_queries
    from tests.acceptance.test_presentation import _client

    client, _ = _client('Sure: [{"query": "Tokat Brücke", "kind": "translation", "why": "German"}, {"query": ""}, 5]')
    assert [p["query"] for p in propose_queries(repo, client, "bridges at Tokat")] == ["Tokat Brücke"]
    with pytest.raises(PlannerError):
        propose_queries(repo, _client("no list")[0], "bridges")
    assert len(review.review(repo)[1]) == 1


def test_included_publications_reach_the_reading_list(repo):
    from dhra.teaching import draft_reading_list
    from tests.acceptance.test_presentation import _client

    review.screen(repo, repo.record.record_id, "include", reason="on topic", actor="r")
    draft_reading_list(repo, _client("draft")[0], course_topic="bridges", actor="r")
    draft = [e for e in repo.events.read_all() if e["type"] == "draft.created"][-1]
    assert "On bridges" in str(draft)
