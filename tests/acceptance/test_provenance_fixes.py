"""Outside searches and model calls are recorded; decks carry claim status."""

import io

import pytest
from pptx import Presentation

from dhra.literature_watch import OPENALEX, LiteratureWatchError, add_watch_query, check_for_updates
from dhra.llm import LLMClient, LLMConfig, log_and_complete
from dhra.methods_document import to_html
from dhra.methods_export import build_methods_statement
from dhra.models import Locator
from dhra.presentation import make_presentation
from dhra.rate_limit import RateLimiter
from dhra.repo import DHRARepo
from tests.acceptance.test_presentation import OUTLINE, _client


class Resp:
    def __init__(self, status):
        self.status_code = status

    def raise_for_status(self):
        pass

    def json(self):
        return {"results": []}


class Session:
    def __init__(self, status=200):
        self.status, self.calls = status, 0

    def get(self, url, *, params, headers, timeout):
        assert "api_key" not in params
        self.calls += 1
        return Resp(self.status)


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path)


def test_literature_queries_appear_in_the_methods_statement(repo):
    add_watch_query(repo, query_text="Tokat bridges", actor="r")
    check_for_updates(repo, session=Session(), limiter=RateLimiter())
    statement = build_methods_statement(repo.events)
    assert [(s.tool, s.query) for s in statement.external_searches] == [("literature_watch", "Tokat bridges")]
    assert "Tokat bridges" in to_html(statement)


def test_exhausted_allowance_stops_the_run(repo):
    for text in ("a", "b"):
        add_watch_query(repo, query_text=text, actor="r")
    session = Session(429)
    with pytest.raises(LiteratureWatchError, match="incomplete"):
        check_for_updates(repo, session=session, limiter=RateLimiter())
    assert session.calls == 1


def test_rate_limit_is_respected_by_waiting(repo, monkeypatch):
    for n in range(OPENALEX.rate_limit.requests + 1):
        add_watch_query(repo, query_text=str(n), actor="r")
    session = Session()
    check_for_updates(repo, session=session, limiter=RateLimiter())
    assert session.calls == OPENALEX.rate_limit.requests + 1


def test_model_calls_are_published_without_secrets(repo):
    client, _ = _client("ok")
    client = LLMClient(LLMConfig("https://x/v1", "SECRET-KEY", "m", profile="uni"), session=client.session)
    log_and_complete(client, repo, purpose="p", messages=[{"role": "user", "content": "hi"}])
    record = build_methods_statement(repo.events).to_dict()["model_invocations"][0]
    assert record["parameters"] == {"profile": "uni", "location": "undeclared", "temperature": 0.0, "max_tokens": 1024}
    assert len(record["prompt_sha256"]) == 64 and "SECRET-KEY" not in str(record)


def test_deck_shows_the_status_of_claims_on_its_excerpts(repo):
    text = "The bridge at Tokat was repaired in 1849 after a storm."
    item, rep = repo.ingest_text(text, source_id="s")
    repo.assess_claim(claim_id="repair", claim_text="repaired", supporting=[Locator(item, rep, 0, len(text))])
    client, _ = _client(__import__("json").dumps(OUTLINE))
    deck = Presentation(io.BytesIO(make_presentation(repo, client, topic="Tokat", lang="en")))
    everything = " ".join(sh.text_frame.text for sl in deck.slides for sh in sl.shapes if sh.has_text_frame)
    assert "E5 supports repair" in everything
