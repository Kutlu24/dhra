"""Regressions from the second agent's review (RA-01..RA-16) and S-15."""

from pathlib import Path

import pytest
import yaml

from dhra.erasure import erase_item
from dhra.export import export_corpus
from dhra.literature_watch import OPENALEX
from dhra.models import Locator
from dhra.presentation import _gather_evidence, excerpt_marks
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.trace import trace_decisions

A = "The bridge at Tokat was repaired in 1849, the governor wrote."
B = "Merchants complained that caravans waited all spring beside the broken crossing until masons arrived."
C = "No repair of any bridge took place that year according to the court register of the district."
GROUNDS = "different archives, different authors: ZEBRAGROUNDS"


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


def add(repo, text, **kw):
    item, rep = repo.ingest_text(text, source_id="s", **kw)
    return Locator(item, rep, 0, len(text))


def run(repo, supporting, contradicting=None, claim="x", why=""):
    return repo.assess_claim_with_independence(claim_id=claim, claim_text="repaired", supporting=supporting,
                                               contradicting=contradicting or [], actor="r", removal_reason=why)[0]


def judge(repo, *locs):
    return repo.assert_independence(item_ids=[l.item_id for l in locs], grounds=GROUNDS, actor="r")


@pytest.mark.parametrize("first_support", [True, False])
def test_a_judgement_cannot_make_evidence_disappear(repo, first_support):
    a, b, c = add(repo, A), add(repo, B), add(repo, C)
    run(repo, [a, b], [c]) if first_support else run(repo, [c])
    judge(repo, a, b)
    with pytest.raises(ValueError, match="Monotonicity"):
        run(repo, [a, b], why="left out")


def test_dropping_a_contradiction_first_does_not_launder_it(repo):
    a, b, c = add(repo, A), add(repo, B), add(repo, C)
    run(repo, [a, b], [c])
    with pytest.raises(ValueError, match="reason"):
        run(repo, [a, b])
    assert run(repo, [a, b], why="the register concerns another bridge").status == Status.SINGLE_WITNESS
    with pytest.raises(ValueError, match="Nothing was recorded"):
        repo.check_judgement_can_count("x")
    judge(repo, a, b)
    with pytest.raises(ValueError, match="Monotonicity"):
        run(repo, [a, b])


def test_later_assessments_retire_the_old_proposal(repo):
    a, copy, d = add(repo, A), add(repo, A + " "), add(repo, B)
    run(repo, [a, copy])
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[d])
    assert repo.descent_proposal("x") is None and repo.independence_inputs("x") == [d]
    with pytest.raises(ValueError):
        repo.confirm_descent_cluster(claim_id="x", representative=a.item_id, actor="r")
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[])
    assert repo.independence_inputs("x") == []


def test_a_refused_run_leaves_nothing_behind(repo):
    a, copy, c = add(repo, A), add(repo, A + " "), add(repo, C)
    repo.assess_claim(claim_id="x", claim_text="repaired", negating=[c])
    before = list(repo.events.read_all())
    with pytest.raises(ValueError, match="Monotonicity"):  # the negating passage is gone and the status would rise
        run(repo, [a, copy], why="left out")
    assert list(repo.events.read_all()) == before


def test_withdrawal_takes_the_corroboration_away(repo):
    a, b = add(repo, A), add(repo, B)
    run(repo, [a, b])
    jid = judge(repo, a, b)
    assert run(repo, [a, b]).status == Status.CORROBORATED
    assert repo.withdraw_independence(judgement_id=jid[:8], reason="same author after all", actor="r") == ["x"]
    assert repo.get_claim_assessment("x").status == Status.SINGLE_WITNESS
    assert run(repo, [a, b]).status == Status.SINGLE_WITNESS
    types = [e["type"] for e in trace_decisions(repo.events)]
    assert "independence.asserted" in types and "independence.withdrawn" in types


def test_erasing_or_withholding_a_collapsed_member_removes_the_grounds(repo, tmp_path):
    a = add(repo, A, redistributable=True)
    copy = add(repo, A + " ", redistributable=False)
    b = add(repo, B, redistributable=True)
    run(repo, [a, copy, b])
    judge(repo, copy, b)
    assert run(repo, [a, copy, b]).status == Status.CORROBORATED
    shared = export_corpus(repo.root, tmp_path / "out", shareable=True)
    assert "ZEBRAGROUNDS" not in (Path(shared) / "events.jsonl").read_text()
    jid = repo.claim_judgements("x")[0]["judgement_id"]
    repo.withdraw_independence(judgement_id=jid, reason="WITHDRAWNWHY the closed copy", actor="r")
    shared = export_corpus(repo.root, tmp_path / "out2", shareable=True)
    text = (Path(shared) / "events.jsonl").read_text()
    assert "WITHDRAWNWHY" not in text and "ZEBRAGROUNDS" not in text
    erase_item(repo, item_id=copy.item_id, actor="r")
    assert repo.get_claim_assessment("x") is None
    assert "ZEBRAGROUNDS" not in (repo.root / "events.jsonl").read_text()
    assert "WITHDRAWNWHY" not in (repo.root / "events.jsonl").read_text()


def test_old_corroborations_are_flagged(repo):
    a, b = add(repo, A), add(repo, B)
    repo.assess_claim(claim_id="old", claim_text="repaired", supporting=[a, b], independence_confirmed=True)
    assert repo.claims_needing_reassessment() == {"old"}


def test_the_actor_of_an_assessment_is_recorded(repo):
    repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[add(repo, A)], actor="ada")
    assert [e["actor"] for e in repo.events.read_all() if e["type"] == "claim.assessed"] == ["ada"]


def test_grounds_are_bounded(repo):
    a, b = add(repo, A), add(repo, B)
    with pytest.raises(ValueError, match="limited"):
        repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds="x" * 5000, actor="r")


def test_long_excerpts_keep_the_hit_and_its_claim(repo):
    text = "alpha " * 200 + "Tokat " + "omega " * 100
    item, rep = repo.ingest_text(text, source_id="s")
    hit = text.index("Tokat")
    repo.assess_claim(claim_id="cited", claim_text="c", supporting=[Locator(item, rep, hit, hit + 5)])
    repo.assess_claim(claim_id="elsewhere", claim_text="e", supporting=[Locator(item, rep, 0, 5)])
    passages = _gather_evidence(repo, "Tokat", max_passages=3, task=None)
    assert "Tokat" in passages[0].text and excerpt_marks(repo, passages) == ["E5 supports cited"]


def test_registry_entry_and_built_in_entry_agree():
    entry = next(e for e in yaml.safe_load(Path("config/sources.yaml").read_text()) if e["id"] == "openalex")
    assert entry["rate_limit"] == {"requests": OPENALEX.rate_limit.requests, "per_seconds": OPENALEX.rate_limit.per_seconds}
    assert entry["identify_as"] == OPENALEX.identify_as and entry["bulk_download"] == OPENALEX.bulk_download
