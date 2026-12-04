"""Pairs of sources close in meaning, offered for a descent check (addendum A2-2).

A candidate is only a question to the researcher. Nothing here sets a verdict:
the pair stays undetermined until a person judges it.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from dhra import labels
from dhra.repo import DHRARepo
from dhra.semantic import Embedder, SemanticError, chunks, index_key

THRESHOLD = 0.8
MAX_SOURCES, MAX_CHUNKS = 40, 20


@dataclass(frozen=True)
class Candidate:
    a: str
    b: str
    similarity: float
    verdict: str = "undetermined"


def propose(repo: DHRARepo, embedder: Embedder, item_ids: list[str], *, threshold: float = THRESHOLD) -> list[Candidate]:
    item_ids = sorted(set(item_ids))[:MAX_SOURCES]
    projection = repo.projection()
    where, by_item = labels.destination(getattr(embedder.config, "base_url", "")), labels.item_labels(repo)
    barred = [i for i in item_ids if not labels.allowed(by_item.get(i, ""), where)]
    if barred:
        raise SemanticError(f"Classified sources may not be sent to this model: {', '.join(barred)}. Nothing was sent.")
    vectors = {}
    for item_id in item_ids:
        reps = projection.reps_by_item.get(item_id) or []
        if not reps:
            continue
        text = projection.representations[reps[-1]].text
        parts = [text[s:e] for s, e in chunks(text)][:MAX_CHUNKS]
        if parts:
            vectors[item_id] = embedder.embed(parts)
    found = []
    names = sorted(vectors)
    for n, a in enumerate(names):
        for b in names[n + 1:]:
            score = float(np.max(vectors[a] @ vectors[b].T))
            if score >= threshold:
                found.append(Candidate(a, b, round(score, 3)))
    model = embedder.config.model
    repo.log_model_invocation(model=model, purpose="descent_candidates", parameters={"index": index_key(model), "destination": where})
    repo.log_tool_invocation(tool="search_by_meaning", purpose="descent_candidates", parameters={
        "query": "", "model": model, "index": index_key(model), "threshold": threshold,
        "candidates": [[c.a, c.b, c.similarity] for c in found]})
    return sorted(found, key=lambda c: -c.similarity)
