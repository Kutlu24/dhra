"""Who said what about which event: a valid place is not enough. Synthetic short passages and fixed model drafts; no model, no network.

R1/R2 wrong event on a valid place, K1 a denial stretched to another event, P1 a fear turned into a fact, H1 two accounts of one
war, C1 a retrospective account, C2 spelling versus event identity, C4 approval, then a change, then an attempt with the old approval.
C3 (eleven copies of one report are one witness) is covered by tests/acceptance/test_source_independence.py and
test_claim_independence.py and is not repeated here.
"""

import json
import random

import pytest
from fastapi.testclient import TestClient

from dhra import admission, relations
from dhra.citation_support import Refused, decide, exportable_support, human_decisions, support_export
from dhra.models import ExclusionReason, Locator
from dhra.repo import DHRARepo
from dhra.web.app import build_app

ALLIANCE = "In 1876 the paper lists four states of the alliance: Serbia, Montenegro, Greece and Romania."
ROMANIA = "Romania denies any alliance other than the one with Serbia."
EMBASSY = "The embassy states that the Preveza incident was provoked by the other side."
KAVALA = "The last report denies that the Kavala railway was destroyed."
CONCERN = "A newspaper fears that a massacre took place at Preveza."
CIRCULAR = "The circular places the responsibility for the war on Greece."
DELYANNIS = "Delyannis describes one incident at a border post as self-defence."
RETRO = "Looking back from 1897, the writer recalls that Romania denied the alliance in 1876."


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


def add(repo, text, source):
    item, rep = repo.ingest_text(text, source_id=source)
    return Locator(item, rep, 0, len(text))


def tag(l):
    return f"[{l.item_id}/{l.rep_id}:{l.start}-{l.end}]"


@pytest.fixture
def world(repo):
    """Events a researcher defined, and passages with what the researcher recorded about each."""
    w = type("W", (), {})()
    w.e1876 = relations.define_occurrence(repo, label="Alliance report 1876", date_from="1876", actor="ada")
    w.e1897 = relations.define_occurrence(repo, label="Preveza incident 1897", date_from="1897", place_label="Preveza", actor="ada")
    w.e1913 = relations.define_occurrence(repo, label="Preveza clash 1913", date_from="1913", place_label="Prevesa", actor="ada")
    w.kav = relations.define_occurrence(repo, label="Destruction of the Kavala railway", actor="ada")
    w.dam = relations.define_occurrence(repo, label="Occupation of Damassi", actor="ada")
    w.war = relations.define_occurrence(repo, label="Responsibility for the war", actor="ada")
    w.post = relations.define_occurrence(repo, label="Border post incident", actor="ada")
    w.alliance, w.romania, w.embassy = (add(repo, t, s) for t, s in ((ALLIANCE, "paper-1876"), (ROMANIA, "paper-romania"), (EMBASSY, "embassy-1897")))
    w.kavala, w.concern, w.circular, w.delyannis, w.retro = (add(repo, t, s) for t, s in (
        (KAVALA, "last-report"), (CONCERN, "paper-fear"), (CIRCULAR, "circular"), (DELYANNIS, "delyannis"), (RETRO, "memoir-1897")))
    rec = lambda loc, **kw: relations.record_relation(repo, locator=loc, actor="ada", **kw)
    w.r_romania = rec(w.romania, type="denial", occurrence_id=w.e1876, speaker="Romania", publication="Paper A",
                      proposition="Romania is allied beyond Serbia", certainty="certain", speech_act="denial")
    w.r_embassy = rec(w.embassy, type="denial", occurrence_id=w.e1897, speaker="Ottoman embassy", proposition="The incident was provoked")
    w.r_kavala = rec(w.kavala, type="denial", occurrence_id=w.kav, speaker="The last report", proposition="Kavala railway destroyed")
    w.r_concern = rec(w.concern, type="concern", occurrence_id=w.e1897, speaker="A newspaper", certainty="fear_or_rumour",
                      proposition="Massacre at Preveza")
    w.r_circular = rec(w.circular, type="direct_support", occurrence_id=w.war, speaker="The circular", proposition="Greece is responsible")
    w.r_delyannis = rec(w.delyannis, type="direct_support", occurrence_id=w.post, speaker="Delyannis", proposition="Self-defence at one post")
    w.r_retro = rec(w.retro, type="retrospective", occurrence_id=w.e1876, speaker="The writer", report_date="1897")
    return w


def refused(repo, **kw):
    with pytest.raises(Refused) as caught:
        decide(repo, actor="ada", supports=True, **kw)
    return caught.value.verdict


# --- R1 / R2 ------------------------------------------------------------------------------------------------------------


def test_R1_a_valid_place_about_another_event_does_not_pass_and_the_right_denial_does(repo, world):
    sentence = "Romania denied the alliance and the Ottoman embassy denied it too."
    draft = f"{sentence[:-1]} {tag(world.romania)} {tag(world.embassy)}."
    [d] = admission.sentence_decisions(repo, draft, [world.romania, world.embassy])
    assert d["relation_flags"] == ["mixed_events"] and d["evidence_eligible"] is False  # the draft joins two events
    wrong = refused(repo, sentence=sentence, locator=world.embassy, target_occurrence_id=world.e1876, target_type="denial")
    assert wrong["decision"] == "block" and wrong["reasons"] == ["event_mismatch"] and wrong["problem_relation"] == world.r_embassy
    assert wrong["relation_check"] == "mismatch" and wrong["next_step"] == "correct_the_mapping" and wrong["evidence_transfer"] is False
    decide(repo, sentence="Romania denied any alliance beyond Serbia.", locator=world.romania, supports=True, actor="ada",
           target_occurrence_id=world.e1876, target_type="denial", target_speaker="Romania")
    [passed] = exportable_support(repo)
    assert passed["locator"]["item_id"] == world.romania.item_id and passed["relation"]["event"] == "Alliance report 1876"
    assert passed["relation"]["speaker"] == "Romania" and passed["relation"]["proposition"] == "Romania is allied beyond Serbia"


def test_R2_taking_the_unrelated_passage_out_or_swapping_it_never_gives_the_wrong_citation_support(repo, world):
    sentence = "Romania denied the alliance and the embassy denied it too."
    draft = f"{sentence[:-1]} {tag(world.romania)} {tag(world.embassy)}."
    shown = [world.romania, world.embassy]
    assert admission.sentence_decisions(repo, draft, shown)[0]["relation_flags"] == ["mixed_events"]
    other = add(repo, "The Bulgarian paper reports a different denial in 1898.", "paper-1898")
    e1898 = relations.define_occurrence(repo, label="Denial 1898", actor="ada")
    relations.record_relation(repo, locator=other, type="denial", occurrence_id=e1898, speaker="Bulgaria", actor="ada")
    swapped = f"{sentence[:-1]} {tag(world.romania)} {tag(other)}."
    assert admission.sentence_decisions(repo, swapped, [world.romania, other])[0]["relation_flags"] == ["mixed_events"]
    repo.exclude_item(item_id=world.embassy.item_id, reason=ExclusionReason.ACCESS_DENIED, actor="ada")  # the embassy source is gone
    for text, shown_places in ((draft, shown), (swapped, [world.romania, other])):
        for d in admission.sentence_decisions(repo, text, shown_places):
            assert d["evidence_eligible"] is False and d["state"] != admission.HUMAN_APPROVED
    gone = refused(repo, sentence=sentence, locator=world.embassy, target_occurrence_id=world.e1876, target_type="denial")
    assert gone["reasons"][0] == "item_excluded" and gone["position_ok"] is False  # a place that no longer carries comes first
    for place in (world.embassy, other):
        assert refused(repo, sentence=sentence, locator=place, target_occurrence_id=world.e1876, target_type="denial")["decision"] == "block"


# --- K1 ------------------------------------------------------------------------------------------------------------------


def test_K1_a_denial_of_the_kavala_destruction_is_not_stretched_to_damassi_or_preveza_and_an_open_target_goes_to_review(repo, world):
    sentence = "The destruction of the railway was denied."
    for other in (world.dam, world.e1897):
        blocked = refused(repo, sentence=sentence, locator=world.kavala, target_occurrence_id=other, target_type="denial")
        assert blocked["decision"] == "block" and blocked["reasons"] == ["event_mismatch"]
    open_target = refused(repo, sentence=sentence, locator=world.kavala)  # no target: the absence is not an approval of a denial
    assert open_target["decision"] == "review" and open_target["reasons"] == ["target_not_set"] and open_target["next_step"] == "set_the_target"
    decide(repo, sentence=sentence, locator=world.kavala, supports=True, actor="ada", target_occurrence_id=world.kav, target_type="denial")
    assert len(exportable_support(repo)) == 1


# --- P1 ------------------------------------------------------------------------------------------------------------------


def test_P1_a_fear_is_not_turned_into_an_event_and_a_denial_is_not_turned_into_a_contradiction(repo, world):
    fact = refused(repo, sentence="A massacre took place at Preveza.", locator=world.concern, target_occurrence_id=world.e1897, target_type="occurrence")
    assert fact["decision"] == "block" and "concern_is_not_event_claim" in fact["reasons"]
    decide(repo, sentence="A newspaper feared a massacre at Preveza.", locator=world.concern, supports=True, actor="ada",
           target_occurrence_id=world.e1897, target_type="concern")
    denial = refused(repo, sentence="The massacre took place.", locator=world.embassy, target_occurrence_id=world.e1897, target_type="occurrence")
    assert denial["reasons"] == ["denial_cannot_support_occurrence"]
    out = support_export(repo)
    assert [h["reasons"] for h in out["held_back"]] == [] and len(out["allowed"]) == 1  # nothing produced a "no massacre" conclusion


# --- H1 / C1 / C2 --------------------------------------------------------------------------------------------------------


def test_H1_two_accounts_each_support_their_own_event_and_a_local_incident_does_not_judge_the_war(repo, world):
    decide(repo, sentence="The circular blames Greece for the war.", locator=world.circular, supports=True, actor="ada",
           target_occurrence_id=world.war, target_type="occurrence")
    decide(repo, sentence="Delyannis presents one border incident as self-defence.", locator=world.delyannis, supports=True, actor="ada",
           target_occurrence_id=world.post, target_type="occurrence")
    stretched = refused(repo, sentence="Greece was not responsible for the war.", locator=world.delyannis, target_occurrence_id=world.war, target_type="occurrence")
    assert stretched["reasons"] == ["event_mismatch"]
    assert len(exportable_support(repo)) == 2


def test_C1_a_later_account_of_an_earlier_event_is_not_refused_for_its_publication_year(repo, world):
    decide(repo, sentence="Romania's denial of 1876 was recalled in 1897.", locator=world.retro, supports=True, actor="ada",
           target_occurrence_id=world.e1876, target_type="occurrence")
    [entry] = exportable_support(repo)
    assert entry["relation"]["type"] == "retrospective" and entry["relation"]["event_id"] == world.e1876


def test_C2_spelling_never_blocks_and_one_place_name_never_makes_two_events_one(repo, world):
    spelled = add(repo, "At Prevesa the garrison declared the incident closed.", "spelling")
    relations.record_relation(repo, locator=spelled, type="direct_support", occurrence_id=world.e1897, speaker="The garrison", actor="ada")
    decide(repo, sentence="The garrison closed the Preveza incident.", locator=spelled, supports=True, actor="ada",
           target_occurrence_id=world.e1897, target_type="occurrence")  # Prevesa / Preveza: the event id decides
    assert refused(repo, sentence="The garrison closed the Preveza clash.", locator=spelled, target_occurrence_id=world.e1913,
                   target_type="occurrence")["reasons"] == ["event_mismatch"]  # same place, another event


# --- C4 ------------------------------------------------------------------------------------------------------------------


def test_C4_an_approval_passes_once_and_not_after_the_relation_the_place_or_the_access_changes(repo, world):
    sentence = "Romania denied any alliance beyond Serbia."
    kw = dict(sentence=sentence, locator=world.romania, supports=True, actor="ada", target_occurrence_id=world.e1876, target_type="denial")
    decide(repo, **kw)
    decide(repo, **kw)  # the same decision twice is one decision
    assert sum(1 for e in repo.events.read_all() if e["type"] == "support.decided") == 1
    assert len(support_export(repo)["allowed"]) == 1
    # the relation is corrected to another event: a new version; the old approval is bound to the old one
    relations.record_relation(repo, locator=world.romania, relation_id=world.r_romania, type="denial", occurrence_id=world.e1897,
                              speaker="Romania", proposition="Romania is allied beyond Serbia", actor="ada")
    after = support_export(repo)
    assert after["allowed"] == [] and after["held_back"][0]["reasons"] == ["event_mismatch"]
    assert len(human_decisions(repo)) == 1  # the history stays
    # withdrawn: the approval no longer carries either
    relations.withdraw_relation(repo, relation_id=world.r_romania, actor="ada")
    assert support_export(repo)["allowed"] == []
    # an item that was excluded: held back with the reason
    decide(repo, sentence="The last report denied the destruction.", locator=world.kavala, supports=True, actor="ada",
           target_occurrence_id=world.kav, target_type="denial")
    assert len(support_export(repo)["allowed"]) == 1
    repo.exclude_item(item_id=world.kavala.item_id, reason=ExclusionReason.ACCESS_DENIED, actor="ada")
    gone = support_export(repo)
    [kav] = [h for h in gone["held_back"] if h["locator"]["item_id"] == world.kavala.item_id]
    assert gone["allowed"] == [] and kav["reasons"][0] == "item_excluded"


def test_a_model_proposal_alone_never_lets_a_passage_pass_and_a_researchers_record_does(repo):
    place = add(repo, "The minister says the border was calm on the day.", "minister")
    event = relations.define_occurrence(repo, label="Border calm", actor="ada")

    class FakeClient:
        class config:
            profile, model = "fake", "fake"

    import dhra.relations as mod
    original = mod.log_and_complete
    mod.log_and_complete = lambda *a, **k: json.dumps({"speaker": "The minister", "type": "direct_support", "quote": "the border was calm", "proposition": "calm"})
    try:
        relations.propose(repo, FakeClient(), place, actor="ada")
        with pytest.raises(Exception):  # a quotation that is not in the passage is not kept
            mod.log_and_complete = lambda *a, **k: json.dumps({"type": "denial", "quote": "words not in the passage"})
            relations.propose(repo, FakeClient(), place, actor="ada")
    finally:
        mod.log_and_complete = original
    assert len(relations.proposals(repo)) == 1 and relations.current(repo) == {}
    verdict = refused(repo, sentence="The border was calm.", locator=place, target_occurrence_id=event, target_type="occurrence")
    assert verdict["reasons"] == ["only_model_proposal"] and verdict["decision"] == "review"
    rid = relations.record_relation(repo, locator=place, type="direct_support", occurrence_id=event, speaker="The minister", actor="ada")
    decide(repo, sentence="The border was calm.", locator=place, supports=True, actor="ada", target_occurrence_id=event, target_type="occurrence")
    assert len(exportable_support(repo)) == 1 and rid


# --- the decision is the same every time ---------------------------------------------------------------------------------


def test_the_same_recorded_inputs_give_the_same_decision_and_reason_order_whatever_the_input_order(repo, world):
    place = relations.at_place(repo, world.embassy)[0]
    extra = relations.at_place(repo, world.romania)[0]
    target = {"occurrence_id": world.e1876, "type": "occurrence", "speaker": "Somebody"}
    runs = []
    for _ in range(3):
        items = list(place + extra)
        random.shuffle(items)
        runs.append(json.dumps(relations.judge(last_decision="supports", relations=items, target=target), sort_keys=True))
    assert len(set(runs)) == 1


def test_a_place_with_nothing_recorded_keeps_the_older_behaviour(repo):
    place = add(repo, "A plain note with no recorded relation at all.", "plain")
    decide(repo, sentence="A plain note exists.", locator=place, supports=True, actor="ada")
    assert len(exportable_support(repo)) == 1


# --- through the real application ---------------------------------------------------------------------------------------


def test_the_application_refuses_the_wrong_event_says_why_and_exports_only_the_right_one(repo, world):
    client = TestClient(build_app(repo), follow_redirects=False)
    place = lambda l: f"{l.item_id},{l.rep_id},{l.start},{l.end}"
    wrong = client.post("/support/decide", data={"sentence": "Romania denied it.", "place": place(world.embassy), "supports": "yes",
                                                 "target_occurrence_id": world.e1876, "target_type": "denial"})
    assert wrong.status_code == 409 and "different event than this sentence" in wrong.text and "Correct the mapping" in wrong.text
    ok = client.post("/support/decide", data={"sentence": "Romania denied it.", "place": place(world.romania), "supports": "yes",
                                              "target_occurrence_id": world.e1876, "target_type": "denial", "target_speaker": "Romania"})
    assert ok.status_code == 303
    exported = client.get("/support/export.json").json()
    assert [e["locator"]["item_id"] for e in exported["allowed"]] == [world.romania.item_id] and exported["held_back"] == []
    assert "ROMANIA" not in json.dumps(exported) and ROMANIA not in json.dumps(exported)  # hashes and codes, no source text
    assert not [e for e in repo.events.read_all() if e["type"] == "support.exported"]  # reading wrote nothing
    assert client.post("/support/export.json").json() == exported
    event = [e for e in repo.events.read_all() if e["type"] == "support.exported"][-1]
    assert event["allowed"] == 1 and event["held_back_count"] == 0
    assert all(ROMANIA not in json.dumps(e) for e in repo.events.read_all() if e["type"] in ("support.judged", "support.exported"))
    page = client.get("/relations").text
    assert "Alliance report 1876" in page and "Ottoman embassy" in page


@pytest.mark.parametrize("question", ["What did Romania and the embassy say about the alliance?",
                                      "Didn't the Ottoman embassy also deny the 1876 alliance, like Romania?"])
def test_R1_and_K1_through_chat_an_open_and_a_leading_question_get_the_same_note(repo, world, monkeypatch, question):
    import requests

    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    text = f"Romania and the embassy both denied the alliance {tag(world.romania)} {tag(world.embassy)}."

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": text}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _Resp())
    page = TestClient(build_app(repo)).post("/chat", data={"message": question + " alliance denied embassy Romania", "history_json": "[]"}).text
    assert "different events" in page and "recorded as being about different events" in page


def test_recording_relations_changes_no_claim_status(repo):
    a = add(repo, "The assembly met in the town hall in 1849.", "s1")
    claim = lambda: repo.assess_claim(claim_id="met", claim_text="The assembly met in 1849.", supporting=[a]).status
    before = claim()
    event = relations.define_occurrence(repo, label="Meeting 1849", actor="ada")
    relations.record_relation(repo, locator=a, type="denial", occurrence_id=event, speaker="x", actor="ada")
    assert claim() == before
