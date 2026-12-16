"""Citation check of chat answers, claim status in reading lists, model location."""

import pytest

from dhra.chat import answer
from dhra.citations import annotate, check_answer
from dhra.llm import load_profiles
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.teaching import draft_reading_list
from tests.acceptance.test_presentation import _client

TEXT = "The bridge at Tokat was repaired in 1849 after a storm."


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path)
    item, rep = r.ingest_text(TEXT, source_id="s")
    r.assess_claim(claim_id="repair", claim_text="repaired", supporting=[Locator(item, rep, 0, len(TEXT))])
    r.loc = Locator(item, rep, 0, len(TEXT))
    return r


def test_citations_are_checked_against_what_was_shown(repo):
    l = repo.loc
    good = f"{l.item_id}/{l.rep_id}:0-{len(TEXT)}"
    text = (f"The bridge was repaired after a storm. [{good}] It was built by the Romans long before. "
            "The governor paid for everything [dead/beef:1-9].")
    result = check_answer(repo, text, [l])
    assert result["cited"] == [{"locator": good, "status": "E5 supports repair"}]
    assert result["unknown"] == ["dead/beef:1-9"]
    assert result["uncited"] == ["It was built by the Romans long before."]


def test_chat_answers_carry_the_check(repo):
    client, _ = _client("The bridge was certainly rebuilt in marble.")
    result = answer(repo, client, question="Tokat", history=[])
    assert result.check["uncited"] == ["The bridge was certainly rebuilt in marble."]


def test_reading_list_states_claim_status(repo):
    client, _ = _client("PRIMARY SOURCES FROM YOUR CORPUS: ...")
    draft_reading_list(repo, client, course_topic="Tokat", actor="r")
    drafts = [e for e in repo.events.read_all() if e["type"] == "draft.created"]
    assert "CLAIM STATUS OF THE CORPUS EXCERPTS" in str(drafts[-1])


def test_model_location_is_declared_never_guessed():
    env = {"DHRA_GLM_BASE_URL": "https://x/v1", "DHRA_GLM_API_KEY": "k", "DHRA_GLM_LOCATION": "external"}
    assert load_profiles(env)[0].config.location == "external"
    assert load_profiles({**env, "DHRA_GLM_LOCATION": ""})[0].config.location == ""
    with pytest.raises(ValueError):
        load_profiles({**env, "DHRA_GLM_LOCATION": "somewhere"})


def test_quotes_must_stand_word_for_word_in_a_shown_passage(repo):
    from dhra.models import Passage

    shown = Passage(locator=repo.loc, text=TEXT, score=1.0, rationale="")
    good = 'The source says "the bridge at Tokat was repaired in 1849" and then "was repaired ... after a storm".'
    bad = 'The source says "the bridge at Tokat was rebuilt in marble by 1850".'
    assert check_answer(repo, good, [repo.loc], passages=[shown])["unverified_quotes"] == []
    assert check_answer(repo, bad, [repo.loc], passages=[shown])["unverified_quotes"] == ["the bridge at Tokat was rebuilt in marble by 1850"]
    assert check_answer(repo, bad, [repo.loc])["unverified_quotes"] == []  # no passages given: nothing to compare with


def test_unsourced_sentences_are_marked_and_the_text_is_unchanged(repo):
    from dhra.citations import annotate

    l = repo.loc
    text = f"The bridge was repaired after a storm [{l.item_id}/{l.rep_id}:0-{len(TEXT)}]. It was built by the Romans long before.\nYes."
    segments = annotate(text)
    assert "".join(s["text"] for s in segments) == text
    assert [s["unsourced"] for s in segments] == [False, True, False]


def test_chat_finds_a_passage_for_a_question_in_ordinary_words(repo):
    client, _ = _client("The bridge was repaired in 1849 [x].")
    asked = "When was the bridge at Tokat repaired?"
    assert answer(repo, client, question=asked, history=[], retrieval="literal").evidence == ()  # the old phrase search finds nothing
    found = answer(repo, client, question=asked, history=[])
    assert [p.text for p in found.evidence] == [TEXT]
    assert found.answer and found.check["uncited"] == ["The bridge was repaired in 1849 [x]."]


def test_editorial_sigla_and_the_questions_own_words_are_not_false_quotations(repo):
    from dhra.models import Passage

    text = "He gave thanks to master William of [A21b] Leubelfingen, a knight from Bavaria."
    shown = Passage(locator=repo.loc, text=text, score=1.0, rationale="")
    answer_text = 'It names "master William of Leubelfingen, a knight" and asks about "Count William Werner of Zimmern".'
    assert check_answer(repo, answer_text, [repo.loc], passages=[shown])["unverified_quotes"] == ["Count William Werner of Zimmern"]
    assert check_answer(repo, answer_text, [repo.loc], passages=[shown], question="When did Count William Werner of Zimmern die?")["unverified_quotes"] == []


def test_an_answer_that_cites_nothing_gets_one_note_not_a_mark_on_every_sentence(repo):
    from dhra.citations import annotate

    refusal = "I do not know the answer to this. The excerpts say nothing about the matter."
    assert not any(s["unsourced"] for s in annotate(refusal))
    assert check_answer(repo, refusal, [repo.loc])["cites_nothing"] is True
    l = repo.loc
    mixed = f"The bridge was repaired after a storm [{l.item_id}/{l.rep_id}:0-{len(TEXT)}]. It was built by the Romans long before."
    assert any(s["unsourced"] for s in annotate(mixed)) and check_answer(repo, mixed, [l])["cites_nothing"] is False


def test_a_lead_in_that_ends_with_a_colon_is_not_a_statement_but_its_list_items_still_are(repo):
    l = repo.loc
    good = f"[{l.item_id}/{l.rep_id}:0-{len(TEXT)}]"
    answer = f"Based on the provided evidence, the sources state the following about the bridge:\n* The bridge was repaired in 1849 {good}.\n* It was paid for by the governor himself."
    check = check_answer(repo, answer, [l])
    assert check["uncited"] == ["* It was paid for by the governor himself."]  # the lead-in is not listed; an uncited item still is
    assert [s["unsourced"] for s in annotate(answer)] == [False, False, True]
    assert check_answer(repo, "The sources state the following:", [l])["short_claims"] == []
