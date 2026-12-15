"""C2: a counter query's hit is a match, not a refutation. Synthetic text, fake model, no network."""

import pytest

from dhra.disconfirm import disconfirm_search, propose_and_run_disconfirmation
from dhra.drafting import get_draft
from dhra.llm import LLMClient, LLMConfig
from dhra.repo import DHRARepo

CLAIM = "Grain prices rose"


class Model(LLMClient):
    def __init__(self, reply):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.reply = reply

    def complete(self, messages, **kw):
        return self.reply


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def draft(repo, text, queries):
    repo.ingest_text(text, source_id="s")
    return get_draft(repo, propose_and_run_disconfirmation(repo, Model(queries), claim_text=CLAIM, actor="r")).text


def test_a_hit_that_repeats_the_claim_is_a_match_and_no_refutation(repo):
    repo.ingest_text("Grain prices rose in Tokat.", source_id="s")
    result = disconfirm_search(repo, CLAIM, ["prices rose"])
    assert result.has_query_matches() is True
    text = draft(repo, "Grain prices rose in Tokat.", "prices rose")
    assert "has not been assessed" in text
    assert "Refuting-looking" not in text and "refut" not in text.lower().replace("refutation-oriented", "")
    assert "found no refuting" not in text.lower()


def test_the_old_name_is_a_documented_alias_with_the_same_answer(repo):
    repo.ingest_text("Grain prices rose in Tokat.", source_id="s")
    result = disconfirm_search(repo, CLAIM, ["prices rose"])
    assert result.found_refuting_evidence() == result.has_query_matches() is True
    assert "alias" in (type(result).found_refuting_evidence.__doc__ or "").lower()


def test_an_opposite_statement_is_also_only_a_match(repo):
    text = draft(repo, "Grain prices fell sharply that year.", "prices fell")
    assert "has not been assessed" in text and "prices fell" in text
    assert not repo.projection().claims  # nothing was assessed, no E4/E7 assigned


def test_an_unrelated_match_is_only_a_match(repo):
    text = draft(repo, "The mill at Amasya burned in spring.", "mill")
    assert "has not been assessed" in text and not repo.projection().claims


def test_an_empty_result_says_so_without_claiming_anything_about_the_past(repo):
    text = draft(repo, "The mill at Amasya burned in spring.", "zzzz")
    assert "no matching passage" in text.lower()
    assert "does not show that" in text.lower()
    assert not repo.projection().claims


def test_a_model_that_proposes_only_blank_queries_is_refused(repo):
    repo.ingest_text("Grain prices rose in Tokat.", source_id="s")
    with pytest.raises(ValueError, match="no disconfirmation queries"):
        propose_and_run_disconfirmation(repo, Model(" \n\n  "), claim_text=CLAIM, actor="r")
    assert not list(e for e in repo.events.read_all() if e["type"] == "draft.created")


def test_the_draft_separates_intent_match_and_researchers_assessment(repo):
    text = draft(repo, "Grain prices rose in Tokat.", "prices rose")
    for label in ("QUERY: prices rose", "search intent:", "match:", "researcher's assessment: none recorded"):
        assert label in text
