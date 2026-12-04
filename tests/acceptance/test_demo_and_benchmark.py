"""The guided demonstration, the public-page gate and the measuring tool. No network."""

import json

import pytest
from fastapi.testclient import TestClient

from dhra import benchmark, demo
from dhra.repo import DHRARepo
from dhra.status import Status
from dhra.web.app import build_app


def test_the_demonstration_is_what_it_says(tmp_path):
    d = demo.build(tmp_path)
    assert d.claim.status == Status.CONTESTED
    assert all(v["matches"] for v in d.verified)
    assert not d.check["unknown"] and len(d.check["cited"]) == 4
    assert d.search_hits and any(hits for _q, hits in d.counter)
    assert demo.presentation(d)[:2] == b"PK"


def test_pages_and_the_visitor_store(tmp_path):
    repo = DHRARepo(tmp_path)
    client = TestClient(build_app(repo))
    before = demo.instance().repo.events.path.read_text()
    page = client.get("/demo?q=Gazette").text
    assert demo.instance().repo.events.path.read_text() == before  # a visitor's search is not written down
    assert "first fired upon from some neighbouring houses" in page and "E4" in page
    assert "doi.org/10.1038/sdata.2016.18" in client.get("/methodology").text
    client.cookies.set("dhra_lang", "de")
    assert "Quellenkritik" in client.get("/methodology").text
    assert client.get("/benchmark").status_code == 200 and client.get("/demo/presentation.pptx").status_code == 200
    assert not list(repo.events.read_all())  # the visitor's own corpus is untouched


def test_the_open_demo_waits_for_the_launch_gate(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_READ_ONLY", "1")
    client = TestClient(build_app(DHRARepo(tmp_path)))
    assert client.get("/demo").status_code == 404 and 'href="/methodology"' not in client.get("/").text
    monkeypatch.setenv("DHRA_PUBLIC_PAGES", "1")
    assert client.get("/demo").status_code == 200 and 'href="/methodology"' in client.get("/").text


GOLD = {"name": "check of the tool", "annotator": "test", "expert_reviewed": False,
        "documents": [{"id": "a", "text": "The grain price rose."}, {"id": "b", "text": "Weavers complained."}],
        "questions": [{"id": "q1", "query": "grain price", "relevant": [{"document": "a", "quote": "grain price"}]},
                      {"id": "q2", "query": "unrelated words", "relevant": [{"document": "b", "quote": "Weavers"}]}]}


def test_measuring(tmp_path):
    gold = tmp_path / "gold.json"
    gold.write_text(json.dumps(GOLD))
    result = benchmark.run(gold)
    literal = result["results"]["literal_phrase"]
    assert literal["mean"]["recall@5"] == 0.5 and literal["questions"][0]["reciprocal_rank"] == 1.0
    assert result["gold"]["expert_reviewed"] is False and result["run"]["at"]
    gold.write_text(json.dumps({**GOLD, "questions": [{"id": "x", "query": "q", "relevant": [{"document": "a", "quote": "not there"}]}]}))
    with pytest.raises(benchmark.BenchmarkError, match="not in document"):
        benchmark.run(gold)


def test_score():
    out = benchmark.score([("a", 0, 5), ("b", 0, 5)], [("b", 2, 3), ("c", 0, 1)])
    assert out["precision@1"] == 0 and out["recall@5"] == 0.5 and out["reciprocal_rank"] == 0.5
