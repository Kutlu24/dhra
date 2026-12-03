"""Regression tests for evidence status: contradictions survive the
independence run, and independence is never assumed (spec sections 0.4, 7.3)."""

import pytest
from fastapi.testclient import TestClient

from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.web.app import build_app

ENGLISH = "The governor of Tokat reported on the third of May that the grain store had burned during the night."
GERMAN = "Am dritten Mai meldete der Statthalter von Tokat, der Getreidespeicher sei in der Nacht niedergebrannt."
OTHER = "The grain store stood unharmed all summer, according to the toll clerk."


def add(repo, text):
    item, rep = repo.ingest_text(text, source_id="synthetic")
    return Locator(item_id=item, rep_id=rep, start=0, end=len(text))


def line(loc):
    return f"{loc.item_id},{loc.rep_id},{loc.start},{loc.end}"


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path)


def run(repo, supporting, **more):
    return repo.assess_claim_with_independence(claim_id="c", claim_text="The store burned.", supporting=supporting, **more)[0]


def test_translation_is_not_an_independent_witness(repo):
    assert run(repo, [add(repo, ENGLISH), add(repo, GERMAN)]).status == Status.SINGLE_WITNESS


def test_web_independence_run_keeps_contradicting_evidence(repo):
    a, b, c = add(repo, ENGLISH), add(repo, GERMAN), add(repo, OTHER)
    client = TestClient(build_app(repo))
    response = client.post("/claims/assess", data={"claim_id": "c", "claim_text": "The store burned.",
                           "supporting": f"{line(a)}\n{line(b)}", "contradicting": line(c), "run_independence": "true"},
                           follow_redirects=False)
    assert response.status_code == 303
    claim = repo.get_claim_assessment("c")
    assert claim.status == Status.CONTESTED and claim.contradicting == (c,)


def test_recorded_grounds_allow_e2_through_the_web(repo):
    a, b = add(repo, ENGLISH), add(repo, GERMAN)
    run(repo, [a, b])
    client = TestClient(build_app(repo))
    assert "Grounds for independence" in client.get("/claims/c").text
    ids = [a.item_id, b.item_id]
    assert client.post("/claims/c/independence", data={"item_ids": ids, "grounds": "  "}).status_code == 400
    response = client.post("/claims/c/independence", data={"item_ids": ids, "grounds": "two separate archives"},
                           follow_redirects=False)
    assert response.status_code == 303
    claim = repo.get_claim_assessment("c")
    assert claim.status == Status.CORROBORATED
    assert "two separate archives" in client.get("/claims/c").text  # section 7.3: displayed with the claim


def test_rerunning_without_new_grounds_cannot_raise_status(repo):
    a, b = add(repo, ENGLISH), add(repo, GERMAN)
    run(repo, [a, b])
    assert run(repo, [a, b]).status == Status.SINGLE_WITNESS


def test_assertion_does_not_override_detected_descent(repo):
    a, b = add(repo, ENGLISH), add(repo, ENGLISH + " Further news follows.")
    repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds="claimed", actor="r")
    assert run(repo, [a, b]).status == Status.SINGLE_WITNESS


def test_researcher_chooses_the_representative(repo):
    a, b = add(repo, ENGLISH), add(repo, ENGLISH + " Further news follows.")
    run(repo, [a, b])
    assert {a.item_id, b.item_id} <= set(repo.corpus_version().item_ids)
    client = TestClient(build_app(repo))
    response = client.post("/claims/c/representative", data={"representative": b.item_id}, follow_redirects=False)
    assert response.status_code == 303
    assert a.item_id not in repo.corpus_version().item_ids
    assert repo.get_claim_assessment("c").supporting == (b,)
