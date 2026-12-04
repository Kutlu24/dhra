"""Retrieval measurements on a labelled set (Master sections 19, 81;
docs/evaluation/BENCHMARK_PROTOCOL.md).

    dhra benchmark GOLD.json --out results.json [--meaning] [--rerank]

The gold file: {"name", "annotator", "expert_reviewed": bool,
"documents": [{"id", "text"}],
"questions": [{"id", "query", "relevant": [{"document", "quote"}]}]}.
A relevant quotation counts as found when a returned passage of its document
overlaps it. Each result file records what ran, when and on what, so that a
number can be traced to a run. Existing result files are never overwritten.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import tempfile
import time
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import mean

from dhra import hybrid
from dhra.evidence import search as literal_search
from dhra.repo import DHRARepo
from dhra.rerank import RerankConfig, Reranker
from dhra.semantic import CHUNKER_VERSION, EmbedConfig, Embedder

KS = (1, 5, 10)


class BenchmarkError(ValueError):
    pass


def load(path: str | Path) -> tuple[dict, str]:
    raw = Path(path).read_bytes()
    try:
        gold = json.loads(raw)
        documents = {d["id"]: d["text"] for d in gold["documents"]}
        assert gold["name"] and gold["annotator"] and isinstance(gold["expert_reviewed"], bool) and gold["questions"]
        for q in gold["questions"]:
            assert q["id"] and q["query"] and q["relevant"]
            for r in q["relevant"]:
                if r["quote"] not in documents[r["document"]]:
                    raise BenchmarkError(f"question {q['id']}: the quotation is not in document {r['document']}")
    except (KeyError, TypeError, AssertionError, ValueError) as exc:
        if isinstance(exc, BenchmarkError):
            raise
        raise BenchmarkError("the gold file does not have the required fields (see dhra/benchmark.py)") from exc
    return gold, hashlib.sha256(raw).hexdigest()


def score(found: list[tuple[str, int, int]], relevant: list[tuple[str, int, int]]) -> dict:
    """found and relevant are (document, start, end); found is in rank order."""
    def hits(one):
        return [i for i, r in enumerate(relevant) if r[0] == one[0] and one[1] < r[2] and r[1] < one[2]]

    out = {}
    for k in KS:
        top = found[:k]
        out[f"precision@{k}"] = sum(1 for f in top if hits(f)) / k
        out[f"recall@{k}"] = len({i for f in top for i in hits(f)}) / len(relevant)
    gains, seen = [], set()
    for f in found[:10]:
        new = [i for i in hits(f) if i not in seen]
        seen.update(new)
        gains.append(1 if new else 0)
    ideal = sum(1 / math.log2(n + 2) for n in range(min(len(relevant), 10)))
    out["ndcg@10"] = sum(g / math.log2(n + 2) for n, g in enumerate(gains)) / ideal if ideal else 0.0
    out["reciprocal_rank"] = next((1 / n for n, f in enumerate(found, 1) if hits(f)), 0.0)
    return out


def run(gold_path: str | Path, *, meaning: bool = False, rerank: bool = False) -> dict:
    gold, digest = load(gold_path)
    embedder = reranker = None
    if meaning:
        if (config := EmbedConfig.from_env()) is None:
            raise BenchmarkError("--meaning needs DHRA_EMBED_*")
        embedder = Embedder(config)
    if rerank:
        if (rr := RerankConfig.from_env()) is None:
            raise BenchmarkError("--rerank needs DHRA_RERANK_*")
        reranker = Reranker(rr)
    with tempfile.TemporaryDirectory() as work:
        repo = DHRARepo(work)
        ids = {}
        for d in gold["documents"]:
            item_id, _rep = repo.ingest_text(d["text"], source_id=d["id"], redistributable=False)
            ids[item_id] = d["id"]
        texts = {d["id"]: d["text"] for d in gold["documents"]}
        variants = {q["query"]: [str(v) for v in q.get("variants", [])] for q in gold["questions"]}
        systems = {"literal_phrase": lambda q: literal_search(repo, q, limit=max(KS)).evidence,
                   "literal_with_variants": lambda q: literal_search(repo, q, limit=max(KS), variants=variants[q]).evidence,
                   "words_bm25": lambda q: hybrid.search(repo, q, limit=max(KS)).passages}
        if embedder:
            systems["hybrid"] = lambda q: hybrid.search(repo, q, embedder=embedder, limit=max(KS)).passages
        if reranker:
            systems["hybrid_reranked" if embedder else "words_reranked"] = lambda q: hybrid.search(
                repo, q, embedder=embedder, reranker=reranker, limit=max(KS)).passages
        results = {}
        for name, system in systems.items():
            rows = []
            for question in gold["questions"]:
                relevant = [(r["document"], texts[r["document"]].index(r["quote"]),
                             texts[r["document"]].index(r["quote"]) + len(r["quote"])) for r in question["relevant"]]
                began = time.perf_counter()
                passages = system(question["query"])
                seconds = time.perf_counter() - began
                found = [(ids[p.locator.item_id], p.locator.start, p.locator.end) for p in passages]
                rows.append({"question": question["id"], "seconds": round(seconds, 4), "returned": found, **score(found, relevant)})
            results[name] = {"mean": {m: round(mean(r[m] for r in rows), 4) for m in rows[0] if m not in ("question", "returned")},
                             "questions": rows}
    try:
        dhra_version = version("dhra")
    except PackageNotFoundError:
        dhra_version = "unknown"
    return {"gold": {"name": gold["name"], "sha256": digest, "annotator": gold["annotator"], "expert_reviewed": gold["expert_reviewed"],
                     "documents": len(gold["documents"]), "questions": len(gold["questions"])},
            "run": {"at": datetime.now(timezone.utc).isoformat(), "dhra": dhra_version, "python": platform.python_version(),
                    "chunker": CHUNKER_VERSION, "embedding_model": embedder.config.model if embedder else "",
                    "reranker_model": reranker.config.model if reranker else ""},
            "results": results}
