"""K: screening decisions are a person's, with reasons and history; a model only suggests. H reads the counts from them."""

import pytest

from dhra.discovery import Record, review
from dhra.discovery.saved import save
from dhra.flow import build_flow
from dhra.llm import LLMClient, LLMConfig
from dhra.repo import DHRARepo


class Model(LLMClient):
    def __init__(self, reply):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.reply = reply

    def complete(self, messages, **kw):
        return self.reply


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.ids = []
    for n in range(3):
        rec = Record.from_dict({"title": f"On bridges {n}", "authors": ["Kaya"], "year": 1990 + n, "doi": f"10.1234/abc{n}"})
        save(r, rec, actor="r")
        r.ids.append(rec.record_id)
    return r


def entry(repo, n=0):
    return review.review(repo)[1][n]


def test_a_decision_without_a_reason_is_not_recorded(repo):
    for decision in ("include", "uncertain", "exclude"):
        with pytest.raises(ValueError, match="reason"):
            review.screen(repo, repo.ids[0], decision, reason="  ", actor="ada")
    assert not [e for e in repo.events.read_all() if e["type"] == "review.screened"]


def test_a_model_suggestion_changes_no_decision_and_counts_as_none(repo):
    review.screen(repo, repo.ids[0], "include", reason="on topic", actor="ada")
    suggestion = review.suggest(repo, Model('{"suggestion": "exclude", "reason": "title looks off-topic"}'), repo.ids[0])
    assert suggestion["suggestion"] == "exclude"
    e = next(x for x in review.review(repo)[1] if x.record.record_id == repo.ids[0])
    assert e.decision == "include" and e.suggestion["suggestion"] == "exclude"
    assert build_flow(repo)["screening"]["exclude"] == 0


def test_a_record_with_only_a_suggestion_is_not_excluded(repo):
    review.suggest(repo, Model('{"suggestion": "exclude", "reason": "off topic"}'), repo.ids[1])
    screening = build_flow(repo)["screening"]
    assert screening["exclude"] == 0 and screening["undecided"] == 3


def test_an_unusable_suggestion_is_refused_and_nothing_is_recorded(repo):
    with pytest.raises(ValueError, match="by hand"):
        review.suggest(repo, Model("I think so"), repo.ids[0])
    assert not [e for e in repo.events.read_all() if e["type"] == "review.suggested"]


def test_deciding_twice_keeps_the_last_and_the_earlier_one_is_traceable(repo):
    review.screen(repo, repo.ids[0], "exclude", reason="not on Tokat", actor="ada")
    review.screen(repo, repo.ids[0], "include", reason="it does cover Tokat after all", actor="grace")
    e = entry(repo)
    assert e.decision == "include" and e.decided_by == "grace"
    assert e.history == ({"decision": "exclude", "reason": "not on Tokat", "actor": "ada"},)
    assert "Earlier decisions: exclude by ada" in review.report_markdown(repo)


def test_manual_screening_without_any_model_shows_who_decided_in_the_report_and_the_flow(repo):
    review.screen(repo, repo.ids[0], "exclude", reason="not on Tokat", actor="ada")
    review.screen(repo, repo.ids[1], "uncertain", reason="abstract unclear", actor="ada")
    review.screen(repo, repo.ids[2], "include", reason="on topic", actor="ada")
    assert "decided by ada" in review.report_markdown(repo)
    screening = build_flow(repo)["screening"]
    assert (screening["include"], screening["uncertain"], screening["exclude"], screening["undecided"]) == (1, 1, 1, 0)
    assert screening["exclude_by_reason"] == {"not on Tokat": 1}
