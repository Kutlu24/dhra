"""Citation check of chat answers, claim status in reading lists, model location."""

import pytest

from dhra.chat import answer
from dhra.citations import check_answer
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
