"""E: offline replay, rebuild vs re-run, no network, and distinctive markers kept out of logs, errors and exports."""

import json
import logging
import socket

import pytest
from fastapi.testclient import TestClient

from dhra import agent
from dhra.claim_compare import compare_assessments
from dhra.erasure import erase_item
from dhra.export import export_corpus
from dhra.models import Locator
from dhra.replay import NOT_VERIFIABLE, rebuild_matches_rerun, replay_summary
from dhra.repo import DHRARepo
from dhra.web.app import build_app

A = "The bridge at Tokat was repaired in 1849, the governor wrote."
B = "Merchants complained that caravans waited all spring beside the broken crossing until masons arrived."
C = "No repair of any bridge took place that year according to the court register of the district."


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def add(repo, text):
    item, rep = repo.ingest_text(text, source_id="s")
    return Locator(item, rep, 0, len(text))


def story(repo):
    a, b, c = add(repo, A), add(repo, B), add(repo, C)
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[a], actor="ada")
    repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds="two archives", actor="grace")
    repo.assess_claim_with_independence(claim_id="x", claim_text="repaired", supporting=[a, b], actor="ada")
    repo.assess_claim(claim_id="y", claim_text="no repair", supporting=[], contradicting=[], actor="ada", search_scope="all")
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[a, b], contradicting=[c], actor="ada")
    return a, b, c


def test_replaying_the_same_events_twice_gives_equal_summaries(repo):
    story(repo)
    events = list(repo.events.read_all())
    assert replay_summary(events) == replay_summary(json.loads(json.dumps(events)))
    summary = replay_summary(events)
    assert [a["status"] for a in summary["claims"]["x"]] == ["E5", "E2", "E4"]


def test_the_summary_ignores_time_but_not_order_or_content(repo):
    story(repo)
    events = list(repo.events.read_all())
    later = [{**e, "ts": "2099-01-01T00:00:00+00:00", "run_id": "other"} for e in events]
    assert replay_summary(later) == replay_summary(events)
    assessed = [i for i, e in enumerate(events) if e["type"] == "claim.assessed" and e["claim_id"] == "x"]
    swapped = list(events)
    swapped[assessed[0]], swapped[assessed[1]] = swapped[assessed[1]], swapped[assessed[0]]
    assert replay_summary(swapped) != replay_summary(events)  # order is input
    changed = [{**e, "status": "E1"} if i == assessed[2] else e for i, e in enumerate(events)]
    assert replay_summary(changed) != replay_summary(events)


def test_a_rebuilt_decision_is_not_a_verified_one(repo):
    story(repo)
    result = rebuild_matches_rerun(repo)
    assert result["x"] == "matches" and result["y"] == "matches"  # E4 and E6 can be re-run from the record
    repo.assess_claim_with_independence(claim_id="z", claim_text="z", supporting=[add(repo, A + " z"), add(repo, B + " z")], actor="a")
    assert rebuild_matches_rerun(repo)["z"] == NOT_VERIFIABLE  # E1/E2 inputs are not in the record as such


def test_a_recorded_status_that_today_s_rules_would_not_give_is_reported_as_differing(repo):
    story(repo)
    events = [json.loads(l) for l in repo.events.path.read_text().splitlines()]
    last = max(i for i, e in enumerate(events) if e["type"] == "claim.assessed" and e["claim_id"] == "x")
    events[last]["status"] = "E7"
    repo.events.path.write_text("".join(json.dumps(e, sort_keys=True) + "\n" for e in events))
    assert rebuild_matches_rerun(repo)["x"] == "differs"


def test_the_whole_flow_runs_with_the_network_closed(repo, monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("a network connection was attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    story(repo)
    compare_assessments(repo, "x")
    run_id = agent.plan(repo, objective="o", queries=["bridge"], counter_queries=["register"], actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    assert agent.execute(repo, run_id) == "done"
    export_corpus(repo.root, repo.root.parent / "out", shareable=True)
    assert TestClient(build_app(repo)).get("/claims/x/compare").status_code == 200


def test_an_erased_source_marker_is_in_no_log_error_page_or_export(repo, caplog, tmp_path):
    caplog.set_level(logging.DEBUG)
    keep, victim = add(repo, A), None
    item, rep = repo.ingest_text("The register says ZEBRASECRET about the bridge at Tokat.", source_id="s")
    victim = Locator(item, rep, 0, 40)
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[keep], actor="ada")
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[keep], contradicting=[victim], actor="ada")
    client = TestClient(build_app(repo))
    assert "ZEBRASECRET" in client.get("/claims/x/compare").text
    run_id = agent.plan(repo, objective="o", queries=["bridge"], counter_queries=[], actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    agent.execute(repo, run_id)
    erase_item(repo, item_id=item, actor="ada")
    out = export_corpus(repo.root, tmp_path / "out")
    page = client.get("/claims/x/compare")
    for text in (repo.events.path.read_text(), caplog.text, page.text, "".join(p.read_text(errors="ignore") for p in out.rglob("*") if p.is_file())):
        assert "ZEBRASECRET" not in text


def test_operational_logs_carry_no_source_text_during_a_run(repo, caplog):
    caplog.set_level(logging.DEBUG)
    repo.ingest_text("The register says ZEBRALOG about the bridge.", source_id="s")
    run_id = agent.plan(repo, objective="o", queries=["bridge", "ZEBRALOG"], counter_queries=[], actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    agent.execute(repo, run_id)
    assert all("ZEBRALOG" not in r.getMessage() for r in caplog.records)
