"""One decision about model-written text: draft or evidence. Synthetic documents and fixed model outputs; no model, no network.

Marker words (ZEBRA...) stand in for restricted or erased text.
"""

import json

import pytest

from dhra import admission
from dhra.admission import (DRAFT_CITED, DRAFT_INVALID, DRAFT_SHORT, DRAFT_UNCITED, HUMAN_APPROVED, REVIEW_STALE,
                            answer_decision, sentence_decisions, turn_state)
from dhra.chat import answer as chat_answer
from dhra.citation_support import HUMAN, check_support, decide, exportable_support
from dhra.citations import check_answer
from dhra.erasure import erase_item
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.models import ExclusionReason

A = "The assembly decided by majority after a long debate in the town hall."
B = "The assembly decided unanimously after a long debate in the town hall ZEBRAB."


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


def add(repo, text, source="s"):
    item, rep = repo.ingest_text(text, source_id=source)
    return Locator(item, rep, 0, len(text))


def tag(l, start=None, end=None):
    return f"[{l.item_id}/{l.rep_id}:{l.start if start is None else start}-{l.end if end is None else end}]"


def states(repo, answer, shown, **kw):
    return [d["state"] for d in sentence_decisions(repo, answer, shown, **kw)]


# --- short answers: a draft, never evidence, never called false ---------------------------------------------------

@pytest.mark.parametrize("word", ["Yes.", "Evet.", "Ja.", "Oui.", "All agreed.", "They agreed."])
def test_short_claims_without_a_place_never_reach_the_evidence_channel(repo, word):
    a = add(repo, A)
    check = check_answer(repo, word, [a])
    assert check["no_valid_citation"] and check["short_claims"] == [word]
    assert check["uncited"] == [] and check["cites_nothing"] is False  # not labelled as a false statement
    decision = answer_decision(check)
    assert decision["state"] == "draft" and decision["evidence_eligible"] is False and decision["needs_review"]
    assert "short_claims_without_place" in decision["reasons"]
    assert states(repo, word, [a]) == [DRAFT_SHORT]
    assert not any(d["evidence_eligible"] for d in sentence_decisions(repo, word, [a]))


def test_a_heading_is_not_a_claim_and_a_short_answer_can_still_be_shown(repo):
    a = add(repo, A)
    check = check_answer(repo, "# Summary\n\nAll agreed.", [a])
    assert check["short_claims"] == ["All agreed."]  # the heading is not listed
    assert check["uncited"] == []


def test_a_short_sentence_in_an_answer_that_does_cite_is_not_called_unsourced(repo):
    a = add(repo, A)
    check = check_answer(repo, f"The assembly decided by majority in the hall {tag(a)}. Yes.", [a])
    assert check["no_valid_citation"] is False and check["uncited"] == []


# --- a sentence has its own place only ----------------------------------------------------------------------------

def test_the_second_sentence_does_not_inherit_the_first_ones_place(repo):
    a = add(repo, A)
    answer = f"The assembly decided by majority in the hall {tag(a)}. Nobody opposed it at all during the debate."
    got = sentence_decisions(repo, answer, [a])
    assert [d["state"] for d in got] == [DRAFT_CITED, DRAFT_UNCITED]
    assert got[1]["locators"] == []
    assert check_answer(repo, answer, [a])["uncited"] == ["Nobody opposed it at all during the debate."]


def test_a_place_after_the_full_stop_belongs_to_the_sentence_before(repo):
    a = add(repo, A)
    answer = f"The assembly decided by majority in the hall. {tag(a)} Nobody opposed it at all during the debate."
    assert states(repo, answer, [a]) == [DRAFT_CITED, DRAFT_UNCITED]


def test_several_places_and_unicode_offsets(repo):
    text = "Çarşı yangını sırasında vali “köprüyü onarın” dedi ve ustalar geldi."  # offsets count characters, not bytes
    a = add(repo, text)
    part = Locator(a.item_id, a.rep_id, 0, 10)
    answer = f"Vali köprünün onarılmasını emretti {tag(part)} {tag(a)}."
    check = check_answer(repo, answer, [a, part])
    assert [c["locator"].split(":")[1] for c in check["cited"]] == ["0-10", f"0-{len(text)}"] and check["unknown"] == []
    over = f"Vali köprünün onarılmasını emretti {tag(a, 0, len(text) + 1)}."
    assert check_answer(repo, over, [a])["unknown_reasons"] and DRAFT_INVALID in states(repo, over, [a])


@pytest.mark.parametrize("make, reason", [
    (lambda l: tag(l, 20, 5), "reversed_or_empty"),
    (lambda l: tag(l, 5, 5), "reversed_or_empty"),
    (lambda l: tag(l, 0, 9999), "out_of_range"),
    (lambda l: f"[{l.item_id}/NOREP:0-9]", "unknown_representation"),
    (lambda l: "[nope/nope:0-9]", "unknown_representation"),
])
def test_a_made_up_or_impossible_place_confirms_nothing(repo, make, reason):
    a = add(repo, A)
    answer = f"The assembly decided by majority in the hall {make(a)}."
    check = check_answer(repo, answer, [a])
    assert check["cited"] == [] and list(check["unknown_reasons"].values()) == [reason] and check["no_valid_citation"]
    assert states(repo, answer, [a]) == [DRAFT_INVALID]
    assert sentence_decisions(repo, answer, [a])[0]["reasons"] == [reason]
    assert reason in "".join(answer_decision(check)["reasons"])


def test_a_place_in_another_item_that_was_not_shown_confirms_nothing(repo):
    a, b = add(repo, A, "a"), add(repo, B, "b")
    check = check_answer(repo, f"The assembly decided by majority in the hall {tag(b)}.", [a])
    assert check["unknown_reasons"] == {f"{b.item_id}/{b.rep_id}:0-{len(B)}": "not_shown"}


# --- a quotation is compared with the place it is attributed to ---------------------------------------------------

def test_a_quotation_must_stand_in_the_passage_its_own_sentence_cites(repo):
    a, b = add(repo, A, "a"), add(repo, B, "b")
    passages = [_passage(repo, a), _passage(repo, b)]
    wrong = f"The record says “decided unanimously after a long debate” {tag(a)}."  # words of B, cited to A
    right = f"The record says “decided unanimously after a long debate” {tag(b)}."
    assert check_answer(repo, wrong, [a, b], passages)["unverified_quotes"] == ["decided unanimously after a long debate"]
    assert check_answer(repo, right, [a, b], passages)["unverified_quotes"] == []


def test_an_everyone_agreed_sentence_cited_to_the_majority_text_stays_a_model_draft(repo):
    a, b = add(repo, A, "a"), add(repo, B, "b")
    answer = f"Everybody agreed on it in the end {tag(a)}."
    [d] = sentence_decisions(repo, answer, [a, b])
    assert d["state"] == DRAFT_CITED and d["evidence_eligible"] is False and d["reasons"] == ["support_unconfirmed"]
    assert exportable_support(repo) == []


def _passage(repo, l):
    from dhra.models import Passage
    return Passage(locator=l, text=repo.resolve(l).text, score=1.0, rationale="test")


# --- a person's decision is the only way in, and it must still stand -------------------------------------------------

SENTENCE = "The assembly decided by majority after a long debate."


def approved(repo, l):
    decide(repo, sentence=SENTENCE, locator=l, supports=True, actor="ada")
    return f"{SENTENCE} {tag(l)}"


def test_a_researcher_approved_sentence_is_exportable_and_the_model_suggestion_is_not(repo):
    a = add(repo, A)
    answer = approved(repo, a)
    [d] = sentence_decisions(repo, answer, [a])
    assert d["state"] == HUMAN_APPROVED and d["evidence_eligible"] is True
    assert [e["decided_by"] for e in exportable_support(repo)] == ["ada"]
    assert check_support(repo, [(SENTENCE, a)])[0]["category"] == HUMAN


def test_an_approval_for_another_sentence_or_another_place_passes_nothing(repo):
    a, b = add(repo, A, "a"), add(repo, B, "b")
    approved(repo, a)
    other = f"The assembly decided unanimously after a long debate. {tag(a)}"
    assert states(repo, other, [a, b]) == [DRAFT_CITED]
    moved = f"{SENTENCE} {tag(b)}"
    assert states(repo, moved, [a, b]) == [DRAFT_CITED]


def test_an_approval_stops_carrying_when_the_item_is_excluded_superseded_or_erased(repo):
    a, b, c = add(repo, A, "a"), add(repo, A + " one", "b"), add(repo, A + " two", "c")
    for l in (a, b, c):
        decide(repo, sentence=SENTENCE, locator=l, supports=True, actor="ada")
    assert len(exportable_support(repo)) == 3
    repo.exclude_item(item_id=a.item_id, reason=ExclusionReason.ACCESS_DENIED, actor="ada")  # access withdrawn
    repo.create_representation(item_id=b.item_id, kind="corrected", producer="p", producer_version="1", text=A + " ONE", parent_rep_id=b.rep_id)
    erase_item(repo, item_id=c.item_id, actor="ada")
    assert exportable_support(repo) == []
    for l, why in ((a, "item_excluded"), (b, "representation_superseded")):
        [d] = sentence_decisions(repo, f"{SENTENCE} {tag(l)}", [l])
        assert d["state"] == REVIEW_STALE and d["reasons"] == [why] and d["evidence_eligible"] is False
    assert check_support(repo, [(SENTENCE, b)])[0]["category"] != HUMAN
    assert "no longer applies" in check_support(repo, [(SENTENCE, b)])[0]["reason"]
    events = [e for e in repo.events.read_all() if e["type"] == "support.decided"]
    assert {e["locator"]["item_id"] for e in events} >= {a.item_id, b.item_id}  # the old decisions stay in the log


def test_a_researcher_decision_is_the_only_way_a_model_suggestion_counts(repo):
    a = add(repo, A)
    assert exportable_support(repo) == []
    out = check_support(repo, [(SENTENCE, a)])  # no model asked: not assessed, not "no support"
    assert out[0]["category"] == "not assessed"


# --- why a turn has no answer, and what the log keeps --------------------------------------------------------------

def test_zero_results_a_failed_search_a_failed_model_and_no_model_are_four_different_states():
    kinds = {
        turn_state(found=0, asked=False, absence_note="none", llm_error=None),
        turn_state(found=0, asked=False, absence_note=None, llm_error=None, search_error="OSError"),
        turn_state(found=3, asked=True, absence_note=None, llm_error="boom"),
        turn_state(found=3, asked=False, absence_note=None, llm_error=None),
        turn_state(found=3, asked=True, absence_note=None, llm_error=None),
    }
    assert kinds == {"no_results", "search_error", "model_error", "not_run", "draft"}


def test_a_search_that_fails_is_reported_as_failed_not_as_finding_nothing(repo, monkeypatch):
    def broken(*a, **k):
        raise OSError("index unreadable")
    monkeypatch.setattr("dhra.chat.hybrid.search", broken)
    result = chat_answer(repo, None, question="anything at all here", history=[])
    assert result.state == "search_error" and result.search_error == "OSError" and result.absence_note is None


def test_the_log_keeps_codes_and_the_rule_version_not_text(repo, monkeypatch):
    from dhra.llm import LLMClient
    a = add(repo, A + " ZEBRAA")
    class Fixed:
        config = type("C", (), {"profile": "p", "model": "m"})()
    monkeypatch.setattr("dhra.chat.log_and_complete", lambda *a_, **k: "Yes.")
    monkeypatch.setattr("dhra.chat._retrieval_tools", lambda: (None, None))
    result = chat_answer(repo, Fixed(), question="assembly debate majority", history=[])
    assert result.state == "draft" and result.check["decision"]["reasons"] == ["no_valid_place", "short_claims_without_place"]
    [event] = [e for e in repo.events.read_all() if e["type"] == "proposal.checked"]
    assert event["rule_version"] == admission.RULE_VERSION and event["reasons"] == ["no_valid_place", "short_claims_without_place"]
    assert "Yes" not in json.dumps(event) and "ZEBRAA" not in json.dumps(event)


def test_the_same_recorded_inputs_give_the_same_decisions(repo):
    a, b = add(repo, A, "a"), add(repo, B, "b")
    approved(repo, a)
    answer = f"{SENTENCE} {tag(a)} Everybody agreed in the end {tag(b)} [x/y:9-1]. Yes."
    first = sentence_decisions(repo, answer, [a, b])
    assert first == sentence_decisions(repo, answer, [a, b])
    assert json.dumps(check_answer(repo, answer, [a, b]), sort_keys=True) == json.dumps(check_answer(repo, answer, [a, b]), sort_keys=True)


# --- source roles: what a person recorded about the source a sentence rests on ---------------------------------------


def test_a_sentence_resting_only_on_a_source_with_a_recorded_role_is_told_apart(repo):
    from dhra import source_roles

    one, other = add(repo, A, "almanac"), add(repo, B, "gazette")
    answer = f"The assembly decided by majority {tag(one)}."
    assert states(repo, answer, [one]) == [DRAFT_CITED]  # no role recorded: nothing is concluded from the words
    source_roles.set_role(repo, item_id=one.item_id, role="satire", actor="a")
    got = sentence_decisions(repo, answer, [one])[0]
    assert got["state"] == admission.DRAFT_ROLE_LIMITED and got["evidence_eligible"] is False
    assert got["reasons"] == ["support_unconfirmed", "rests_only_on_satire"] and got["roles"] == ["satire"]
    mixed = f"The assembly decided by majority {tag(one)} {tag(other)}."  # one place is from a source without a role
    assert states(repo, mixed, [one, other]) == [DRAFT_CITED]
    source_roles.set_role(repo, item_id=one.item_id, role="", actor="a")  # taken back
    assert states(repo, answer, [one]) == [DRAFT_CITED]


def test_a_researchers_approval_stands_and_carries_the_role_with_it(repo):
    from dhra import source_roles

    place = add(repo, A, "almanac")
    sentence = "The assembly decided by majority after a long debate in the town hall."
    decide(repo, sentence=sentence, locator=place, supports=True, actor="anna")
    source_roles.set_role(repo, item_id=place.item_id, role="secondary_summary", actor="anna")
    assert states(repo, f"{sentence} {tag(place)}", [place]) == [HUMAN_APPROVED]  # the researcher's call is theirs
    [entry] = exportable_support(repo)
    assert entry["source_role"] == "secondary_summary" and entry["decided_by"] == "anna"


def test_the_answer_decision_names_the_role_in_reason_codes_only(repo):
    from dhra import source_roles

    place = add(repo, A, "almanac")
    source_roles.set_role(repo, item_id=place.item_id, role="repeated_report", actor="a")
    check = check_answer(repo, f"The assembly decided by majority {tag(place)}.", [place])
    check["role_limited"] = admission.role_limited(repo, f"The assembly decided by majority {tag(place)}.", [place])
    decision = answer_decision(check)
    assert decision["reasons"] == ["rests_only_on_repeated_report"] and decision["needs_review"] and decision["evidence_eligible"] is False
    assert "assembly" not in json.dumps(decision)
