"""Feature A: why did a claim's assessment change? Read-only comparison of two assessments.

All text is synthetic. Distinctive markers (ZEBRA...) stand in for restricted or erased text.
"""

import json

import pytest
from fastapi.testclient import TestClient

from dhra.claim_compare import CompareError, compare_assessments, list_assessments
from dhra.erasure import erase_item
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.web.app import build_app

A = "The bridge at Tokat was repaired in 1849, the governor wrote ZEBRAA."
B = "Merchants complained that caravans waited all spring beside the broken crossing until masons arrived."
C = "No repair of any bridge took place that year according to the court register of the district ZEBRAC."
GROUNDS = "different archives, different authors"


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


def add(repo, text):
    item, rep = repo.ingest_text(text, source_id="s")
    return Locator(item, rep, 0, len(text))


def assess(repo, supporting, contradicting=None, why="", claim="x", text="repaired"):
    return repo.assess_claim(claim_id=claim, claim_text=text, supporting=supporting, contradicting=contradicting or [],
                             actor="ada", removal_reason=why)


def events_count(repo):
    return len(list(repo.events.read_all()))


def test_no_claim_is_an_error(repo):
    with pytest.raises(CompareError, match="no such claim"):
        compare_assessments(repo, "nope")


def test_a_single_assessment_has_nothing_to_compare(repo):
    assess(repo, [add(repo, A)])
    result = compare_assessments(repo, "x")
    assert result["state"] == "single"
    assert len(result["assessments"]) == 1
    assert "before" not in result


def test_default_is_the_last_two_and_reads_write_nothing(repo):
    a, c = add(repo, A), add(repo, C)
    assess(repo, [a])
    assess(repo, [a], [c])
    before = events_count(repo)
    result = compare_assessments(repo, "x")
    assert events_count(repo) == before
    assert result["state"] == "compared"
    assert result["before"]["status"] == "E5" and result["after"]["status"] == "E4"
    assert [p["locator"]["item_id"] for p in result["evidence"]["added"]] == [c.item_id]
    assert result["evidence"]["added"][0]["role"] == "contradicting"
    assert [p["role"] for p in result["evidence"]["unchanged"]] == ["supporting"]
    assert result["evidence"]["removed"] == []
    assert result["evidence"]["added"][0]["text"].startswith("No repair")


def test_same_status_still_shows_the_difference_in_evidence_and_wording(repo):
    a, b, d = add(repo, A), add(repo, B), add(repo, "A third and different report of repairs at the bridge, from another hand.")
    assess(repo, [a, b], text="the bridge was repaired")
    assess(repo, [a, b, d], text="the bridge was repaired in 1849")
    result = compare_assessments(repo, "x")
    assert result["status_changed"] is False
    assert result["text_changed"] is True
    assert len(result["evidence"]["added"]) == 1


def test_a_role_change_at_the_same_place_is_one_changed_passage_not_two_documents(repo):
    a = add(repo, A)
    assess(repo, [a])
    repo.assess_claim(claim_id="x", claim_text="repaired", contradicting=[a], actor="ada")
    result = compare_assessments(repo, "x")
    assert result["evidence"]["added"] == [] and result["evidence"]["removed"] == []
    assert [(p["role_before"], p["role_after"]) for p in result["evidence"]["role_changed"]] == [("supporting", "contradicting")]


def test_a_removed_contradiction_is_listed_with_its_reason(repo):
    a, c = add(repo, A), add(repo, C)
    assess(repo, [a], [c])
    assess(repo, [a], why="the register concerns another bridge")
    result = compare_assessments(repo, "x")
    assert [p["locator"]["item_id"] for p in result["evidence"]["removed"]] == [c.item_id]
    assert result["reasoning"]["after"]["removal_reason"] == "the register concerns another bridge"
    assert result["reasoning"]["before"]["removal_reason"] is None


def test_selection_by_sequence_number_and_invalid_selection(repo):
    a, b, c = add(repo, A), add(repo, B), add(repo, C)
    assess(repo, [a])
    assess(repo, [a, b])
    assess(repo, [a, b], [c])
    seqs = [e["seq"] for e in list_assessments(repo, "x")]
    assert len(seqs) == 3
    result = compare_assessments(repo, "x", before=seqs[0], after=seqs[2])
    assert (result["before"]["seq"], result["after"]["seq"]) == (seqs[0], seqs[2])
    for bad in ({"before": 9999, "after": seqs[2]}, {"before": seqs[2], "after": seqs[2]}, {"before": seqs[2], "after": seqs[0]},
                {"before": seqs[0]}):
        with pytest.raises(CompareError):
            compare_assessments(repo, "x", **bad)


def test_the_same_input_gives_the_same_output(repo):
    a, b, c = add(repo, A), add(repo, B), add(repo, C)
    assess(repo, [a, b])
    assess(repo, [b, a], [c])
    first = json.dumps(compare_assessments(repo, "x"), sort_keys=True)
    assert json.dumps(compare_assessments(repo, "x"), sort_keys=True) == first


def test_rule_judgement_and_grounds_are_separate_fields_and_missing_ones_are_unrecorded(repo):
    a, b = add(repo, A), add(repo, B)
    assess(repo, [a, b])  # no independence run: nothing recorded about the rule
    jid = repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds=GROUNDS, actor="grace")
    repo.assess_claim_with_independence(claim_id="x", claim_text="repaired", supporting=[a, b], actor="ada")
    result = compare_assessments(repo, "x")
    assert result["after"]["status"] == "E2"
    before, after = result["reasoning"]["before"], result["reasoning"]["after"]
    assert before["rule"] == "not recorded" and before["judgements"] == "not recorded"
    assert after["rule"] and after["rule"] != "not recorded"
    assert [j["judgement_id"] for j in after["judgements"]] == [jid]
    assert after["judgements"][0]["grounds"] == GROUNDS and after["judgements"][0]["actor"] == "grace"
    assert after["automatic_note"] and "judged by grace" in after["automatic_note"]
    assert after["removal_reason"] is None  # the automatic note is never passed off as a researcher's reason


def test_the_old_passage_is_read_from_its_own_representation(repo):
    item, rep = repo.ingest_text(A, source_id="s")
    first = Locator(item, rep, 0, len(A))
    assess(repo, [first])
    repo.ingest_text(B, source_id="s")
    assess(repo, [first, add(repo, B)])
    result = compare_assessments(repo, "x")
    assert result["evidence"]["unchanged"][0]["text"] == A


def test_an_erased_source_leaves_no_text_in_the_comparison_or_the_page(repo):
    a, c = add(repo, A), add(repo, C)
    assess(repo, [a])
    assess(repo, [a], [c])
    erase_item(repo, item_id=c.item_id, actor="ada")
    page = TestClient(build_app(repo)).get("/claims/x/compare")
    assert "ZEBRAC" not in page.text
    assert "ZEBRAC" not in page.content.decode()


def test_an_excluded_source_is_marked_and_the_review_reason_is_shown(repo):
    from dhra.models import ExclusionReason
    a, c = add(repo, A), add(repo, C)
    assess(repo, [a])
    assess(repo, [a], [c])
    repo.exclude_item(item_id=c.item_id, reason=ExclusionReason.RESEARCHER_EXCLUDED, actor="ada")
    result = compare_assessments(repo, "x")
    assert result["evidence"]["added"][0]["excluded"] is True
    assert any("a source was excluded" in r for r in result["review_reasons"])
    assert result["before"]["status"] == "E5" and result["after"]["status"] == "E4"  # both assessments are kept


# --- web -------------------------------------------------------------------------------------


@pytest.fixture
def client(repo):
    return TestClient(build_app(repo))


def test_the_page_shows_both_sides_and_is_read_only(repo, client):
    a, c = add(repo, A), add(repo, C)
    assess(repo, [a])
    assess(repo, [a], [c])
    n = events_count(repo)
    page = client.get("/claims/x/compare")
    assert page.status_code == 200
    assert events_count(repo) == n
    assert "ZEBRAC" in page.text and "E5" in page.text and "E4" in page.text
    assert "compare-side" in page.text


def test_the_claim_page_links_to_the_comparison(repo, client):
    a = add(repo, A)
    assess(repo, [a])
    assess(repo, [a, add(repo, B)])
    assert "/claims/x/compare" in client.get("/claims/x").text


def test_unknown_claim_and_invalid_selection_are_plain_errors(repo, client):
    assert client.get("/claims/nope/compare").status_code == 404
    a = add(repo, A)
    assess(repo, [a])
    assess(repo, [a, add(repo, B)])
    assert client.get("/claims/x/compare?before=99999&after=100000").status_code == 400
    assert client.get("/claims/x/compare?before=abc").status_code == 400


def test_the_page_escapes_html_in_claim_text(repo, client):
    a = add(repo, A)
    assess(repo, [a], text="<script>alert(1)</script>")
    assess(repo, [a, add(repo, B)], text="<script>alert(1)</script>")
    assert "<script>alert(1)</script>" not in client.get("/claims/x/compare").text


@pytest.mark.parametrize("lang", ["en", "de", "fr", "it"])
def test_the_page_is_translated_in_all_four_languages(repo, client, lang):
    a = add(repo, A)
    assess(repo, [a])
    assess(repo, [a, add(repo, B)])
    client.cookies.set("dhra_lang", lang)
    page = client.get("/claims/x/compare")
    assert page.status_code == 200 and "compare." not in page.text


def test_another_projects_claim_is_not_reachable(tmp_path):
    mine, other = DHRARepo(tmp_path / "mine"), DHRARepo(tmp_path / "other")
    a = add(other, A)
    assess(other, [a])
    assess(other, [a, add(other, B)])
    page = TestClient(build_app(mine)).get("/claims/x/compare")
    assert page.status_code == 404 and "ZEBRA" not in page.text


# --- the rule: a rise needs new evidence or a recorded, valid judgement ----------------------


def test_a_bare_new_grounds_flag_cannot_raise_a_claim_to_e2(repo):
    a, b = add(repo, A), add(repo, B)
    first = assess(repo, [a, b])
    assert first.status == Status.ATTESTED
    n = events_count(repo)
    with pytest.raises(ValueError, match="Monotonicity"):
        repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[a, b], independence_confirmed=True,
                          new_grounds=True, actor="ada")
    assert events_count(repo) == n
    assert repo.get_claim_assessment("x").status == Status.ATTESTED


def test_a_judgement_recorded_before_the_previous_assessment_does_not_count(repo):
    a, b = add(repo, A), add(repo, B)
    jid = repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds=GROUNDS, actor="r")
    assess(repo, [a, b])
    with pytest.raises(ValueError, match="Monotonicity"):
        repo.assess_claim(claim_id="x", claim_text="repaired", supporting=[a, b], independence_confirmed=True, new_grounds=True,
                          actor="ada", basis={"judgements": [jid]})


def test_a_recorded_judgement_still_raises_through_the_independence_path(repo):
    a, b = add(repo, A), add(repo, B)
    assess(repo, [a, b])
    repo.assert_independence(item_ids=[a.item_id, b.item_id], grounds=GROUNDS, actor="r")
    new, _, _ = repo.assess_claim_with_independence(claim_id="x", claim_text="repaired", supporting=[a, b], actor="ada")
    assert new.status == Status.CORROBORATED
