"""C3: each query records the snapshot and scope it ran against. Synthetic text, no network, no model unless faked."""

import pytest

from dhra import agent
from dhra.corpus import corpus_version_from_projection, scope_id
from dhra.drafting import list_drafts
from dhra.evidence import search
from dhra.llm import LLMClient, LLMConfig
from dhra.repo import DHRARepo


class Model(LLMClient):
    def __init__(self):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.asked = []

    def complete(self, messages, **kw):
        self.asked.append(messages)
        return "x"


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.ingest_text("Grain prices rose in Tokat.", source_id="s")
    return r


def run_with(repo, queries, counter, *, use_model=False, client=None, before_query=None):
    run_id = agent.plan(repo, objective="grain", queries=queries, counter_queries=counter, actor="r")
    agent.approve(repo, run_id, use_model=use_model, catalogues=[], actor="r")
    if before_query:
        real = agent.evidence_search
        calls = []

        def wrapped(*a, **kw):
            before_query(len(calls))
            calls.append(a[1])
            return real(*a, **kw)

        agent.evidence_search = wrapped
    try:
        state = agent.execute(repo, run_id, client=client)
    finally:
        if before_query:
            agent.evidence_search = real
    steps = [e for e in repo.events.read_all() if e["type"] == "run.step" and e["run_id"] == run_id]
    return state, steps, list_drafts(repo, kinds=("research_run",))[-1].text


def test_the_version_and_the_index_come_from_one_snapshot(repo, monkeypatch):
    real = repo.projection
    taken = {}

    def projection_then_a_write(*a, **kw):
        p = real(*a, **kw)
        if "p" not in taken:  # only the first read is the search's snapshot
            taken["p"] = p
            repo.ingest_text("A document written between the two reads.", source_id="s")
        return p

    monkeypatch.setattr(repo, "projection", projection_then_a_write)
    response = search(repo, "Grain")
    expected = corpus_version_from_projection(taken["p"])
    assert response.corpus_version == expected.manifest_hash and response.corpus_seq == expected.seq
    assert response.corpus_scope == scope_id(expected)


def test_the_scope_id_ignores_the_sequence_number_and_sees_content_changes(repo):
    before = corpus_version_from_projection(repo.projection())
    repo.events.append("run.planned", run_id="r1", objective="o", queries=["q"], counter_queries=[], limits={}, actor="r")
    after = corpus_version_from_projection(repo.projection())
    assert before.manifest_hash != after.manifest_hash and scope_id(before) == scope_id(after)
    repo.ingest_text("Another source.", source_id="s")
    assert scope_id(corpus_version_from_projection(repo.projection())) != scope_id(before)


def test_every_query_records_version_seq_role_limit_and_count_and_run_steps_alone_cause_no_scope_warning(repo):
    state, steps, report = run_with(repo, ["Grain", "prices"], ["Tokat", "missing"])
    queries = [s["detail"] for s in steps if s["name"] in ("retrieve", "counter_evidence")]
    assert len(queries) == 4 and all(d["corpus_version"] and len(d["corpus_version"]) == 64 for d in queries)
    assert all(isinstance(d["corpus_seq"], int) and d["limit"] == agent.PASSAGES_PER_QUERY for d in queries)
    assert [d["result_count"] for d in queries] == [1, 1, 1, 0] and [d["role"] for d in queries] == ["support", "support", "counter", "counter"]
    assert len({d["corpus_scope"] for d in queries}) == 1
    assert "searched against different content" not in report
    assert "report written against corpus version" in report and "searched against corpus version" in report


def test_a_document_added_between_two_searches_is_shown_and_stops_the_model(repo):
    model = Model()

    def add_once(n):
        if n == 1:
            repo.ingest_text("A late arrival about Tokat markets.", source_id="s")

    state, steps, report = run_with(repo, ["Grain", "prices"], ["Tokat"], use_model=True, client=model, before_query=add_once)
    scopes = [s["detail"]["corpus_scope"] for s in steps if s["name"] in ("retrieve", "counter_evidence")]
    assert len(set(scopes)) == 2
    assert "searched against different content" in report
    assert model.asked == [] and state == "done_with_errors"
    synthesis = next(s for s in steps if s["name"] == "synthesis")
    assert synthesis["ok"] is False and "scope" in synthesis["detail"]["error"]
    assert "approve a new run" in report


def test_zero_matches_keep_their_scope_and_are_grouped_and_never_read_as_absence_in_the_past(repo):
    _state, steps, report = run_with(repo, ["zzz1", "zzz2"], [])
    zero = [s["detail"] for s in steps if s["name"] == "retrieve"]
    assert all(d["result_count"] == 0 and "Not found in corpus version" in d["absence"] for d in zero)
    assert "zzz1, zzz2" in report and "not evidence of non-occurrence" in report.lower() or "This is not evidence of non-occurrence" in report


def test_a_failed_query_is_not_a_zero_result(repo, monkeypatch):
    real = agent.evidence_search

    def flaky(repo_, query, **kw):
        if query == "prices":
            raise RuntimeError("index unavailable")
        return real(repo_, query, **kw)

    monkeypatch.setattr(agent, "evidence_search", flaky)
    state, steps, report = run_with(repo, ["Grain", "prices"], [])
    failed = next(s for s in steps if s["detail"].get("query") == "prices")
    assert failed["ok"] is False and failed["detail"]["error"] == "RuntimeError" and "result_count" not in failed["detail"]
    assert state == "done_with_errors" and "failed: prices" in report
    assert "phrases without any result: none" in report


def test_a_full_result_page_is_marked_as_limited(repo):
    for i in range(7):
        repo.ingest_text(f"Grain report {i} from the market of Tokat.", source_id="s")
    _state, steps, report = run_with(repo, ["Grain"], [])
    d = next(s["detail"] for s in steps if s["name"] == "retrieve")
    assert d["result_count"] == agent.PASSAGES_PER_QUERY and d["limited"] is True
    assert "limited" in report


def test_a_step_without_version_data_is_shown_as_not_recorded_and_never_given_the_current_one(repo):
    from dhra.agent import step_scope
    assert step_scope({"query": "q", "found": []}) == {"corpus_version": "not recorded", "corpus_seq": "not recorded"}
    full = step_scope({"corpus_version": "a" * 64, "corpus_seq": 7})
    assert full == {"corpus_version": "a" * 12, "corpus_seq": 7}


def test_a_source_erased_during_the_run_does_not_come_back(repo):
    from dhra.erasure import erase_item
    victim, _rep = repo.ingest_text("Grain prices fell: ZEBRAERASED.", source_id="s")

    run_id = agent.plan(repo, objective="grain", queries=["Grain", "prices"], counter_queries=[], actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    real = agent.evidence_search
    calls = []

    def wrapped(*a, **kw):
        if calls:
            erase_item(repo, item_id=victim, actor="r")
        calls.append(1)
        return real(*a, **kw)

    agent.evidence_search = wrapped
    try:
        assert agent.execute(repo, run_id) == "cancelled"
    finally:
        agent.evidence_search = real
    assert "ZEBRAERASED" not in "".join(str(e) for e in repo.events.read_all())


def test_the_runs_page_shows_the_version_and_marks_old_steps_as_not_recorded(repo):
    from fastapi.testclient import TestClient
    from dhra.web.app import build_app
    run_id = agent.plan(repo, objective="grain", queries=["Grain"], counter_queries=[], actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    agent.execute(repo, run_id)
    old = agent.plan(repo, objective="old", queries=["Grain"], counter_queries=[], actor="r")
    repo.events.append("run.step", run_id=old, name="retrieve", ok=True, detail={"query": "Grain", "found": []})  # as logged before
    page = TestClient(build_app(repo)).get("/runs").text
    assert "searched against corpus version" in page and "corpus version not recorded" in page


def test_the_disconfirmation_draft_names_the_snapshot_of_each_query(repo):
    from dhra.disconfirm import propose_and_run_disconfirmation
    from dhra.drafting import get_draft
    text = get_draft(repo, propose_and_run_disconfirmation(repo, Model_reply("prices rose"), claim_text="Grain prices rose", actor="r")).text
    assert "searched against corpus version" in text and "draft written against corpus version" in text


class Model_reply(LLMClient):
    def __init__(self, reply):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.reply = reply

    def complete(self, messages, **kw):
        return self.reply
