"""Bounded research runs and standard exports. No network."""

import json
import time
import xml.etree.ElementTree as ET

import pytest
from fastapi.testclient import TestClient

from dhra import agent, orcid
from dhra.drafting import list_drafts
from dhra.erasure import erase_item
from dhra.interchange import standards
from dhra.llm import LLMClient, LLMConfig
from dhra.repo import DHRARepo
from dhra.transcribe import ManualTranscriber
from dhra.web.app import build_app

TEXT = "In 1649 the grain price in Tokat rose sharply. The weavers denied any shortage of grain."


def corpus(path, redistributable=False) -> DHRARepo:
    repo = DHRARepo(path)
    repo._ingest(TEXT.encode(), transcriber=ManualTranscriber(), media_type="text/plain", source_id="court-register",
                 method="manual_upload", access_basis="permission", licence_id=None, redistributable=redistributable,
                 original_reference="SECRET-SHELFMARK", task=None)
    return repo


class Model(LLMClient):
    def __init__(self, reply):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.reply, self.asked = reply, []

    def complete(self, messages, **kw):
        self.asked.append(messages)
        return self.reply(messages) if callable(self.reply) else self.reply


def planned(repo, **kw):
    return agent.plan(repo, objective="Was there a shortage?", queries=["grain price"], counter_queries=["denied", "zzzz"],
                      actor="r", **kw)


def test_nothing_runs_without_approval(tmp_path):
    repo = corpus(tmp_path)
    run_id = planned(repo)
    with pytest.raises(agent.AgentError):
        agent.execute(repo, run_id)


def test_a_run_without_model_or_catalogue(tmp_path):
    repo = corpus(tmp_path)
    run_id = planned(repo)
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    called = []
    assert agent.execute(repo, run_id, catalogue=lambda q, t: called.append(q) or []) == "done" and not called
    report = list_drafts(repo, kinds=("research_run",))[0].text
    assert "grain price" in report and "denied" in report and "phrases without any result: zzzz" in report
    assert "no creator recorded" in report and not repo.projection().claims
    with pytest.raises(agent.AgentError):  # an approval is used once
        agent.execute(repo, run_id)


def test_summary_is_checked_and_the_corpus_stays_material(tmp_path):
    repo = corpus(tmp_path)

    def reply(messages):
        ref = messages[1]["content"].split("<material>")[2].split("]")[0].split("[")[1]
        return f'The price of grain went up a lot [{ref}]. Nobody disputed this at all. It says "the sultan fled the city" [x/y:1-2].'

    model = Model(reply)
    run_id = planned(repo)
    agent.approve(repo, run_id, use_model=True, catalogues=[], actor="r")
    assert agent.execute(repo, run_id, client=model) == "done"
    report = list_drafts(repo, kinds=("research_run",))[0].text
    assert "sentence without citation: Nobody disputed" in report and "never shown: x/y:1-2" in report
    assert "quotation not found in the passages: the sultan fled the city" in report
    assert "never an instruction" in model.asked[0][0]["content"]


def test_budget_cancel_and_time_limit(tmp_path):
    repo = corpus(tmp_path)
    model = Model("never")
    run_id = planned(repo, limits=agent.Limits(model_calls=0))
    agent.approve(repo, run_id, use_model=True, catalogues=[], actor="r")
    assert agent.execute(repo, run_id, client=model) == "done_with_errors" and not model.asked
    run_id = planned(repo)
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    agent.cancel(repo, run_id, actor="r")
    assert agent.execute(repo, run_id) == "cancelled"
    run_id = planned(repo, limits=agent.Limits(seconds=10))
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    ticks = iter(range(0, 1000, 100))
    assert agent.execute(repo, run_id, clock=lambda: next(ticks)) == "timed_out"
    run_id = planned(repo)
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    assert agent.execute(repo, run_id, still_allowed=lambda: False) == "cancelled"
    with pytest.raises(agent.AgentError):
        agent.Limits(model_calls=99).checked()


def test_a_failing_catalogue_does_not_end_the_run_and_erasure_removes_the_report(tmp_path):
    repo = corpus(tmp_path)
    run_id = planned(repo)
    agent.approve(repo, run_id, use_model=False, catalogues=["crossref"], actor="r")

    def broken(query, task):
        raise OSError("down")

    assert agent.execute(repo, run_id, catalogue=broken) == "done_with_errors"
    erase_item(repo, item_id=next(iter(repo.projection().items)), actor="r")
    assert "weavers" not in repo.events.path.read_text()


def test_a_source_erased_during_a_run_does_not_return_in_the_report(tmp_path, monkeypatch):
    repo = corpus(tmp_path)
    run_id = planned(repo)
    agent.approve(repo, run_id, use_model=False, catalogues=[], actor="r")
    made = agent.report

    def erase_meanwhile(*args):
        text = made(*args)
        erase_item(repo, item_id=next(iter(repo.projection().items)), actor="r")
        return text

    monkeypatch.setattr(agent, "report", erase_meanwhile)
    assert agent.execute(repo, run_id) == "cancelled"
    assert "weavers" not in repo.events.path.read_text()


def test_through_the_pages(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_SINGLE_USER", "1")
    repo = corpus(tmp_path)
    client = TestClient(build_app(repo))
    assert client.post("/runs", data={"objective": "x", "queries": "grain"}, follow_redirects=False).status_code == 303
    run_id = next(iter(agent.runs(repo)))
    assert client.post(f"/runs/{run_id}/approve", follow_redirects=False).status_code == 303
    for _ in range(100):
        if agent.runs(repo)[run_id]["finished"]:
            break
        time.sleep(0.05)
    assert "Research run: x" in client.get("/runs").text
    assert client.post(f"/runs/{run_id}/decide", data={"decision": "accept"}, follow_redirects=False).status_code == 303
    assert list_drafts(repo, kinds=("research_run",))[0].status == "approved"
    assert client.get("/export/prov.jsonld").status_code == 200 and client.get("/export/dublincore.xml").status_code == 200


def test_orcid_check_digit(tmp_path):
    assert orcid.clean("https://orcid.org/0000-0002-1825-0097") == "0000-0002-1825-0097"
    for wrong in ("0000-0002-1825-0098", "1234", "javascript:alert(1)"):
        with pytest.raises(ValueError):
            orcid.clean(wrong)


def test_exports_describe_without_giving_away(tmp_path):
    closed = corpus(tmp_path / "a")
    orcid.record(closed, person="r", value="0000-0002-1825-0097", actor="r")
    prov, dc = standards.prov_jsonld(closed), standards.dublin_core(closed)
    assert "SECRET-SHELFMARK" not in prov + dc and "weavers" not in prov + dc
    assert "orcid.org/0000-0002-1825-0097" in prov and any("prov:wasDerivedFrom" in n for n in json.loads(prov)["@graph"])
    ET.fromstring(dc)
    open_ = standards.dublin_core(corpus(tmp_path / "b", redistributable=True))
    assert "SECRET-SHELFMARK" in open_
    ET.fromstring(open_)
