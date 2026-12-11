"""Task routing, context limits and hybrid candidates. No network."""

from __future__ import annotations

import json

import numpy as np
import pytest
from fastapi.testclient import TestClient

from dhra import capabilities, hybrid, semantic
from dhra.llm import LLMClient, LLMConfig, LLMError, LLMProfile, load_profiles
from dhra.repo import DHRARepo
from dhra.rerank import RerankConfig, Reranker
from dhra.transcribe import ManualTranscriber
from dhra.web.app import build_app


def profile(pid: str, location: str = "external", model: str = "m") -> LLMProfile:
    return LLMProfile(pid, pid, LLMConfig("http://x/v1", "k", model, profile=pid, location=location))


A, B, C, OWN = profile("a", "institutional"), profile("b", "institutional"), profile("c"), profile("own:1")


@pytest.mark.parametrize("allowed,chosen,wanted,expected,why", [
    ([A, B, C], "", [], "a", ""),                                  # no assignment: as before
    ([A, B, C], "c", [], "c", ""),
    ([A, B, C], "", ["b", "a"], "b", ""),                          # first assigned
    ([A, B, C], "a", ["b", "a"], "a", ""),                         # an assigned choice is kept
    ([A, B, C], "c", ["b", "a"], None, "models.llm_task"),         # an unassigned one is not replaced
    ([C], "", ["a", "c"], None, "models.llm_task"),                # never from the institution to outside by itself
    ([A], "", ["c", "a"], None, "models.llm_task"),                # nor the other way
    ([A], "", ["gone", "a"], "a", ""),
    ([A, OWN], "own:1", ["a"], "own:1", ""),                       # a person's own key, chosen by them
    ([A, OWN], "", [], "a", ""),
    ([A], "zz", [], None, "models.llm_gone"),
])
def test_routing(allowed, chosen, wanted, expected, why):
    env = {"DHRA_TASK_MODELS": json.dumps({"routine": wanted})} if wanted else {}
    found, reason = capabilities.route("routine", allowed, [A, B, C], chosen, env)
    assert (found.id if found else None) == expected and reason == why


@pytest.mark.parametrize("outside", ["https://api.z.ai/api/paas/v4", "http://ollama:11434/v1"])
def test_undeclared_places_are_not_mixed(outside):
    uni = LLMProfile("uni", "uni", LLMConfig("https://gpustack.unibe.ch/v1", "k", "m", profile="uni"))
    other = LLMProfile("other", "other", LLMConfig(outside, "k", "m", profile="other"))
    env = {"DHRA_TASK_MODELS": '{"routine": ["uni", "other"]}'}
    assert capabilities.route("routine", [other], [uni, other], "", env) == (None, "models.llm_task")
    assert capabilities.route("routine", [other], [uni, other], "other", env)[0] is other  # chosen, it may serve
    assert capabilities.route("routine", [uni, other], [uni, other], "", env)[0] is uni


def test_a_broken_assignment_sends_nothing():
    assert capabilities.route("routine", [A], [A], "", {"DHRA_TASK_MODELS": "{not json"}) == (None, "models.routing_broken")
    with pytest.raises(ValueError):
        capabilities.assignments({"DHRA_TASK_MODELS": '{"everything": ["a"]}'})


def test_records_come_from_the_inventory_and_the_operator():
    assert capabilities.registry({})["gpt-oss-120b"].context == 78_000
    env = {"DHRA_MODEL_CAPABILITIES": '[{"model": "gpt-oss-120b", "context": 1000}, {"model": "new", "kind": "llm"}]'}
    records = capabilities.registry(env)
    assert records["gpt-oss-120b"].context == 1000 and records["gpt-oss-120b"].basis == "configured" and "new" in records
    models = '[{"id":"x","base_url":"http://x","model":"gpt-oss-120b","api_key":"k"}]'
    assert load_profiles({"DHRA_LLM_MODELS": models, **env})[0].config.context == 1000


def test_too_long_material_is_refused_not_cut():
    class Never:
        def post(self, *a, **kw):
            raise AssertionError("nothing may be sent")

    client = LLMClient(LLMConfig("http://x/v1", "k", "m", context=2000), session=Never())
    with pytest.raises(LLMError, match="too long"):
        client.complete([{"role": "user", "content": "x" * 9000}])


def test_chunks_keep_pages_and_lines():
    text = "first page " * 20 + "\f" + "[00:00:01] line\n" * 120
    spans = semantic.chunks(text)
    assert all("\f" not in text[s:e] for s, e in spans) and semantic.page_of(text, spans[-1][0]) == 2
    assert all(text[e:e + 1] in ("\n", "") for s, e in spans if s > 300)  # cut at line ends


def corpus(tmp_path) -> DHRARepo:
    repo = DHRARepo(tmp_path)
    for source, text in (("court", "The grain price in Tokat rose sharply."), ("letters", "A letter about the weather."),
                         ("court", "Weavers complained about dyed cloth.")):
        repo._ingest(text.encode(), transcriber=ManualTranscriber(), media_type="text/plain", source_id=source,
                     method="manual_upload", access_basis="permission", licence_id=None, redistributable=False,
                     original_reference=None, task=None)
    return repo


class Meaning:
    """Stands in for an embedding model: texts about prices are alike."""

    class config:
        model = "fake_model"

    def embed(self, texts):
        return np.array([[1.0, 0.0] if ("price" in t or "cost" in t) else [0.0, 1.0] for t in texts], dtype=np.float32)


class Answer:
    def __init__(self, scores):
        self.scores, self.sent = scores, None

    def post(self, url, **kw):
        self.sent = kw["json"]
        documents = kw["json"]["documents"]

        class R:
            def raise_for_status(inner):
                pass

            def json(inner):
                return {"results": [{"index": i, "relevance_score": self.scores(d)} for i, d in enumerate(documents)]}

        return R()


def test_words_meaning_and_reranking(tmp_path):
    repo = corpus(tmp_path)
    words_only = hybrid.search(repo, "weaver")
    assert words_only.notes == ("no_meaning",) and "Weavers" in words_only.passages[0].text
    both = hybrid.search(repo, "cost of weavers", embedder=Meaning())
    assert {"grain" in p.text or "Weavers" in p.text for p in both.passages[:2]} == {True}
    assert "meaning #" in both.passages[0].rationale and not both.notes
    assert all("weather" in p.text for p in hybrid.search(repo, "weather price", embedder=Meaning(), source_id="letters").passages)
    session = Answer(lambda d: 0.9 if "weather" in d else 0.1)
    reranked = hybrid.search(repo, "cost", embedder=Meaning(), reranker=Reranker(RerankConfig("http://x", "rr", "k"), session))
    assert "weather" in reranked.passages[0].text and "reranked (rr" in reranked.passages[0].rationale
    small = Reranker(RerankConfig("http://x", "rr", "k", max_tokens=5), session)
    assert hybrid.search(repo, "cost", embedder=Meaning(), reranker=small).notes == ("too_long",)
    projection = repo.projection()
    for p in reranked.passages:  # every candidate is bound to its exact place
        assert projection.representations[p.locator.rep_id].text[p.locator.start:p.locator.end] == p.text


def test_models_page_and_refusal(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_SINGLE_USER", "1")
    monkeypatch.setenv("DHRA_LLM_MODELS", json.dumps([
        {"id": "one", "base_url": "http://one/v1", "model": "gpt-oss-120b", "api_key": "k"},
        {"id": "two", "base_url": "http://two/v1", "model": "qwen3.8-27b", "api_key": "k"}]))
    monkeypatch.setenv("DHRA_TASK_MODELS", '{"routine": ["two"]}')
    client = TestClient(build_app(DHRARepo(tmp_path)))
    page = client.get("/models").text
    assert "78000" in page and "two" in page
    client.cookies.set("dhra_llm", "one")
    assert client.post("/evidence/variants", data={"q": "x"}).status_code == 409


def test_without_a_default_the_menu_asks_to_choose(tmp_path, monkeypatch):
    monkeypatch.delenv("DHRA_SINGLE_USER", raising=False)  # "first" is then reserved, and nothing stands in for it
    monkeypatch.setenv("DHRA_LLM_MODELS", json.dumps([
        {"id": "first", "base_url": "http://first/v1", "model": "m", "api_key": "k"},
        {"id": "second", "base_url": "http://second/v1", "model": "m", "api_key": "k"}]))
    monkeypatch.setenv("DHRA_TASK_MODELS", '{"reasoning": ["first", "second"]}')
    monkeypatch.setenv("DHRA_MEMBERS_ONLY_MODELS", "first")
    client = TestClient(build_app(DHRARepo(tmp_path)))
    page = client.get("/").text
    assert "Choose a model" in page and "no assigned model is open to you" not in page
    client.cookies.set("dhra_llm", "gone")
    assert "Choose a model" not in client.get("/").text


def test_a_query_quoting_classified_material_is_not_sent_to_the_reranker(tmp_path):
    from dhra import labels

    repo = corpus(tmp_path)
    secret = next(i for i, it in repo.projection().items.items() if it.acquisition.source_id == "letters")
    labels.set_label(repo, target_id=secret, label="restricted", actor="t", justification="test")
    session = Answer(lambda d: 0.5)
    reranker = Reranker(RerankConfig("https://rerank.example.org/v1", "rr", "k"), session)
    quoting = hybrid.search(repo, "A letter about the weather.", reranker=reranker)
    assert session.sent is None and "rerank_blocked" in quoting.notes
    harmless = hybrid.search(repo, "Weavers complained", reranker=reranker)
    assert session.sent is not None and "rerank_blocked" not in harmless.notes
