"""C1: one passage keeps every query that found it. Model and catalogues are off; the text is synthetic."""

import json

from dhra import agent
from dhra.drafting import list_drafts
from dhra.repo import DHRARepo
from dhra.transcribe import ManualTranscriber

TEXT = "Grain prices rose in Tokat."


def corpus(path):
    repo = DHRARepo(path)
    repo._ingest(TEXT.encode(), transcriber=ManualTranscriber(), media_type="text/plain", source_id="s", method="manual_upload",
                 access_basis="permission", licence_id=None, redistributable=False, original_reference=None, task=None)
    return repo


def run(repo, queries, counter):
    run_id = agent.plan(repo, objective="Did grain prices rise?", queries=queries, counter_queries=counter, actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    assert agent.execute(repo, run_id) == "done"
    steps = [e for e in repo.events.read_all() if e["type"] == "run.step" and e["run_id"] == run_id]
    return steps, list_drafts(repo, kinds=("research_run",))[-1].text


def test_one_context_keeps_all_three_queries_and_the_missing_one_stays_visible(tmp_path):
    repo = corpus(tmp_path)
    steps, report = run(repo, ["Grain", "prices"], ["Tokat", "missing"])
    links = [(s["name"], s["detail"]["query"], s["detail"]["matches"]) for s in steps if s["name"] in ("retrieve", "counter_evidence")]
    assert [(n, q, len(m)) for n, q, m in links] == [("retrieve", "Grain", 1), ("retrieve", "prices", 1),
                                                     ("counter_evidence", "Tokat", 1), ("counter_evidence", "missing", 0)]
    exact = {q: TEXT[m[0]["start"]:m[0]["end"]] for _n, q, m in links if m}
    assert exact == {"Grain": "Grain", "prices": "prices", "Tokat": "Tokat"}
    assert all(s["detail"]["detail_version"] == 2 for s in steps if s["name"] in ("retrieve", "counter_evidence"))
    assert len({m[0]["context"] for _n, _q, m in links if m}) == 1  # one context, not three
    audit = next(s for s in steps if s["name"] == "audit")
    assert audit["detail"]["passages"] == 1 and audit["detail"]["queries_without_result"] == ["missing"]
    # the old field is untouched
    assert all(isinstance(s["detail"]["found"], list) for s in steps if s["name"] in ("retrieve", "counter_evidence"))
    # the report prints the text once, lists every query, and the counter section is not empty
    assert report.count(TEXT) == 1
    for q in ("Grain", "prices", "Tokat"):
        assert f'"{q}"' in report
    counter = report.split("POSSIBLE COUNTER-EVIDENCE")[1].split("SOURCES AND WHAT")[0]
    assert "none" not in counter and '"Tokat"' in counter and "shown above" in counter
    assert "phrases without any result: missing" in report


def test_the_same_query_in_both_roles_is_listed_in_both(tmp_path):
    repo = corpus(tmp_path)
    steps, report = run(repo, ["prices"], ["prices"])
    roles = [s["name"] for s in steps if s["name"] in ("retrieve", "counter_evidence")]
    assert roles == ["retrieve", "counter_evidence"]
    assert report.count(TEXT) == 1
    counter = report.split("POSSIBLE COUNTER-EVIDENCE")[1].split("SOURCES AND WHAT")[0]
    assert '"prices"' in counter


def test_a_repeated_query_does_not_repeat_its_link(tmp_path):
    repo = corpus(tmp_path)
    _steps, report = run(repo, ["prices", "prices"], [])
    assert report.split("SEARCHES")[0].count('"prices"') == 1
