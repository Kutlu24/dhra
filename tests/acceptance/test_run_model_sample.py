"""C4: what the model is shown is chosen by a stable rule, and the report says what it was and was not shown."""

import re

from dhra import agent
from dhra.agent import select_shown
from dhra.drafting import list_drafts
from dhra.llm import LLMClient, LLMConfig
from dhra.repo import DHRARepo


class Model(LLMClient):
    def __init__(self, reply):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.reply, self.asked = reply, []

    def complete(self, messages, **kw):
        self.asked.append(messages)
        return self.reply(messages) if callable(self.reply) else self.reply


def passages(n_support, n_counter, both=0):
    found = {}
    for i in range(n_support):
        found[("i", f"s{i}", 0, 9)] = {"role": "support", "query": "q", "text": "t", "links": [{"role": "support", "query": f"q{i % 3}", "start": 0, "end": 1}]}
    for i in range(n_counter):
        found[("i", f"c{i}", 0, 9)] = {"role": "counter", "query": "c", "text": "t", "links": [{"role": "counter", "query": f"c{i % 2}", "start": 0, "end": 1}]}
    for i in range(both):  # one context found by both roles takes one place only
        found[("i", f"b{i}", 0, 9)] = {"role": "support", "query": "q", "text": "t", "links": [
            {"role": "support", "query": "q0", "start": 0, "end": 1}, {"role": "counter", "query": "c0", "start": 0, "end": 1}]}
    return found


def test_both_roles_get_a_place_when_capacity_allows():
    shown, left = select_shown(passages(30, 5), 30)
    roles = {l["role"] for _k, v in shown for l in v["links"]}
    assert len(shown) == 30 and roles == {"support", "counter"}
    assert sum(1 for _k, v in shown if v["links"][0]["role"] == "counter") == 5
    assert len(left) == 5 and all(k[1].startswith("s") for k, _v in left)


def test_the_same_input_gives_the_same_selection_and_the_original_order_is_kept():
    first = select_shown(passages(30, 5), 30)
    again = select_shown(passages(30, 5), 30)
    assert [k for k, _ in first[0]] == [k for k, _ in again[0]] and [k for k, _ in first[1]] == [k for k, _ in again[1]]
    keys = list(passages(30, 5))
    assert [k for k, _ in first[0]] == [k for k in keys if k in {x for x, _ in first[0]}]


def test_a_context_found_by_both_roles_uses_one_place():
    shown, left = select_shown(passages(2, 2, both=1), 10)
    assert len(shown) == 5 and not left


def test_when_capacity_is_too_small_each_role_still_gets_something_and_nothing_is_dropped_silently():
    shown, left = select_shown(passages(10, 10), 4)
    assert len(shown) == 4 and len(left) == 16
    assert {l["role"] for _k, v in shown for l in v["links"]} == {"support", "counter"}
    assert select_shown(passages(10, 0), 4)[0].__len__() == 4  # one role only: it takes everything it can


def test_the_run_shows_the_model_both_roles_and_a_citation_to_a_left_out_place_is_caught(tmp_path):
    repo = DHRARepo(tmp_path)
    for g in range(6):
        for i in range(5):
            repo.ingest_text(f"alpha{g} report number {i} from the grain market", source_id="s")
    for i in range(5):
        repo.ingest_text(f"beta1 dissent number {i} against the grain market", source_id="s")
    reps = {(r.item_id, r.rep_id): r for r in repo.projection().representations.values()}
    seen = {}

    def reply(messages):
        body = messages[1]["content"]
        seen["refs"] = set(re.findall(r"\[([^\]\s]+/[^\]\s]+:\d+-\d+)\]", body))
        outside = next(f"{i}/{r}:0-{len(rep.text)}" for (i, r), rep in sorted(reps.items()) if f"{i}/{r}:0-{len(rep.text)}" not in seen["refs"])
        return f"The market had trouble [{outside}]."

    run_id = agent.plan(repo, objective="grain trouble", queries=[f"alpha{g}" for g in range(6)], counter_queries=["beta1"], actor="r")
    agent.approve(repo, run_id, use_model=True, catalogues=[], actor="r")
    assert agent.execute(repo, run_id, client=Model(reply)) in ("done", "done_with_errors")
    assert len(seen["refs"]) == 30
    assert sum(1 for ref in seen["refs"] if "beta1 dissent" in reps[tuple(ref.split(":")[0].split("/"))].text) == 5
    report = list_drafts(repo, kinds=("research_run",))[0].text
    assert "cites a passage it was never shown" in report
    assert "shown to the model: 30" in report and "left out for capacity: 5" in report
    steps = [e for e in repo.events.read_all() if e["type"] == "run.step" and e["name"] == "synthesis"]
    assert steps[0]["detail"]["shown"] == 30 and steps[0]["detail"]["left_out"] == 5


def test_nothing_is_said_to_have_been_sent_when_the_model_is_off(tmp_path):
    repo = DHRARepo(tmp_path)
    repo.ingest_text("alpha report from the grain market", source_id="s")
    run_id = agent.plan(repo, objective="grain", queries=["alpha"], counter_queries=[], actor="r")
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    agent.execute(repo, run_id)
    report = list_drafts(repo, kinds=("research_run",))[0].text
    assert "model input: not sent (model off)" in report and "shown to the model" not in report


def test_a_run_stopped_by_the_budget_does_not_claim_the_passages_were_sent(tmp_path):
    repo = DHRARepo(tmp_path)
    repo.ingest_text("alpha report from the grain market", source_id="s")
    run_id = agent.plan(repo, objective="grain", queries=["alpha"], counter_queries=[], actor="r", limits=agent.Limits(model_calls=0))
    agent.approve(repo, run_id, use_model=True, catalogues=[], actor="r")
    agent.execute(repo, run_id, client=Model("x"))
    report = list_drafts(repo, kinds=("research_run",))[0].text
    assert "model input: not sent" in report and "shown to the model: " not in report
