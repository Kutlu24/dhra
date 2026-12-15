"""G: a citation's support is checked by a person; a model only suggests. Synthetic text, fake model."""

import json

import pytest

from dhra.citation_support import HUMAN, MODEL, NONE, NOT_ASSESSED, check_support, decide, exportable_support
from dhra.erasure import erase_item
from dhra.export import export_corpus
from dhra.llm import LLMClient, LLMConfig
from dhra.models import Locator
from dhra.repo import DHRARepo

ROSE = "Grain prices rose sharply in Tokat during the spring of 1649."
FELL = "Grain prices fell sharply in Tokat during the spring of 1649."
SENTENCE = "Grain prices rose sharply in Tokat."


class Model(LLMClient):
    def __init__(self, reply):
        super().__init__(LLMConfig("http://x/v1", "k", "fake"))
        self.reply, self.calls = reply, 0

    def complete(self, messages, **kw):
        self.calls += 1
        return self.reply(messages) if callable(self.reply) else self.reply


def says(verdict, quote, n=1):
    return json.dumps([{"n": n, "verdict": verdict, "quote": quote}])


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def add(repo, text):
    item, rep = repo.ingest_text(text, source_id="s")
    return Locator(item, rep, 0, len(text))


def test_an_opposite_passage_never_reaches_the_support_category_even_if_the_model_says_so(repo):
    fell = add(repo, FELL)
    out = check_support(repo, [(SENTENCE, fell)], client=Model(says("supports", "Grain prices fell sharply in Tokat")))
    assert out[0]["category"] == NONE


def test_a_matching_passage_is_only_a_model_suggestion(repo):
    rose = add(repo, ROSE)
    out = check_support(repo, [(SENTENCE, rose)], client=Model(says("supports", "Grain prices rose sharply in Tokat")))
    assert out[0]["category"] == MODEL and exportable_support(repo) == []


def test_a_quote_that_is_not_in_the_passage_is_not_accepted(repo):
    rose = add(repo, ROSE)
    assert check_support(repo, [(SENTENCE, rose)], client=Model(says("supports", "prices rose threefold overnight")))[0]["category"] == NONE


def test_an_answer_about_a_passage_that_was_not_shown_is_caught(repo):
    shown, hidden = add(repo, FELL), add(repo, ROSE)
    out = check_support(repo, [(SENTENCE, hidden)], shown=[shown], client=Model(says("supports", "Grain prices rose sharply in Tokat")))
    assert out[0]["category"] == NOT_ASSESSED and "not shown" in out[0]["reason"]
    out = check_support(repo, [(SENTENCE, shown)], shown=[shown], client=Model(says("supports", "x y z w", n=99)))
    assert out[0]["category"] == NOT_ASSESSED  # an answer for a pair that does not exist is ignored


def test_without_a_model_the_result_is_not_assessed_and_no_call_is_made(repo):
    rose = add(repo, ROSE)
    model = Model("[]")
    assert check_support(repo, [(SENTENCE, rose)])[0]["category"] == NOT_ASSESSED
    assert model.calls == 0


def test_the_same_input_gives_the_same_result(repo):
    rose = add(repo, ROSE)
    model = Model(says("supports", "Grain prices rose sharply in Tokat"))
    first = check_support(repo, [(SENTENCE, rose)], client=model)
    again = check_support(repo, [(SENTENCE, rose)], client=model)
    assert [(r["category"], r["reason"]) for r in first] == [(r["category"], r["reason"]) for r in again]


def test_only_a_person_makes_support_human_approved_and_only_that_is_exportable(repo, tmp_path):
    rose = add(repo, ROSE)
    check_support(repo, [(SENTENCE, rose)], client=Model(says("supports", "Grain prices rose sharply in Tokat")))
    assert exportable_support(repo) == []
    decide(repo, sentence=SENTENCE, locator=rose, supports=True, actor="ada")
    out = check_support(repo, [(SENTENCE, rose)])
    assert out[0]["category"] == HUMAN and [e["decided_by"] for e in exportable_support(repo)] == ["ada"]
    decide(repo, sentence=SENTENCE, locator=rose, supports=False, actor="ada", note="on second reading it does not")
    assert check_support(repo, [(SENTENCE, rose)])[0]["category"] == NONE and exportable_support(repo) == []
    shared = export_corpus(repo.root, tmp_path / "out", shareable=True)
    assert "support.proposed" not in "".join(p.read_text(errors="ignore") for p in shared.rglob("*") if p.is_file())


def test_nothing_of_the_sentence_or_quote_is_stored_and_erasure_takes_the_records_along(repo):
    rose = add(repo, ROSE)
    check_support(repo, [(SENTENCE, rose)], client=Model(says("supports", "Grain prices rose sharply in Tokat")))
    decide(repo, sentence=SENTENCE, locator=rose, supports=True, actor="ada")
    log = repo.events.path.read_text()
    assert "Grain prices rose" not in log.split("support.proposed")[1]
    erase_item(repo, item_id=rose.item_id, actor="ada")
    assert not [e for e in repo.events.read_all() if e["type"].startswith("support.")]


def test_a_classified_passage_is_never_sent_to_an_external_model(repo):
    from dhra.llm import ClassificationError
    rose = add(repo, ROSE)
    repo.events.append("classification.set", target_id=rose.item_id, label="restricted", actor="ada")
    model = Model(says("supports", "Grain prices rose sharply in Tokat"))
    with pytest.raises(ClassificationError):
        check_support(repo, [(SENTENCE, rose)], client=model)
    assert model.calls == 0


def test_asking_for_a_model_when_none_is_set_up_shows_a_page_not_raw_json(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from dhra.models import Locator
    from dhra.repo import DHRARepo
    from dhra.web.app import build_app

    for name in ("DHRA_GLM_BASE_URL", "DHRA_GLM_API_KEY", "DHRA_LLM_MODELS"):
        monkeypatch.delenv(name, raising=False)
    repo = DHRARepo(tmp_path / "store")
    text = "The bridge was repaired in 1849."
    item, rep = repo.ingest_text(text, source_id="s")
    client = TestClient(build_app(repo))
    r = client.post("/support/check", data={"sentence": "It was repaired.", "place": f"{item},{rep},0,{len(text)}", "use_model": "true"})
    assert "text/html" in r.headers["content-type"]
    assert "No model is set up here" in r.text
