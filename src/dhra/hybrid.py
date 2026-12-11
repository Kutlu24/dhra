"""Candidate passages found by words and by meaning together, optionally
reordered by a reranking model (Master section 74).

Like search by meaning this finds places to read, never evidence: the
evidence search stays literal. Each candidate says how it was found and is
bound to an exact locator (and a page, where the text marks pages).
"""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, replace

from dhra import labels
from dhra.models import Locator, Passage
from dhra.repo import DHRARepo
from dhra.rerank import RerankError, Reranker
from dhra.semantic import Embedder, SemanticError, _current_texts, chunks, page_of, search_by_meaning

POOL = 40  # candidates taken from each way of searching
RRF = 60  # reciprocal rank fusion: the usual constant
_WORD = re.compile(r"\w{2,}", re.UNICODE)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.casefold())


def by_words(texts: dict[str, tuple[str, str]], query: str, limit: int) -> list[tuple[str, int, int]]:
    """BM25 over the same passages search by meaning uses. A word of four
    letters or more also matches longer words that begin with it."""
    terms = list(dict.fromkeys(_words(query)))
    documents = [((rep_id, s, e), Counter(_words(text[s:e]))) for rep_id, (_i, text) in texts.items() for s, e in chunks(text)]
    if not terms or not documents:
        return []
    average = sum(sum(c.values()) for _k, c in documents) / len(documents) or 1.0
    counts = [{t: (sum(n for w, n in c.items() if w.startswith(t)) if len(t) >= 4 else c[t]) for t in terms} for _k, c in documents]
    holding = {t: sum(1 for row in counts if row[t]) for t in terms}
    scored = []
    for (key, words), row in zip(documents, counts):
        length = sum(words.values())
        score = sum(math.log(1 + (len(documents) - holding[t] + 0.5) / (holding[t] + 0.5)) * row[t] * 2.2 /
                    (row[t] + 1.2 * (0.25 + 0.75 * length / average)) for t in terms if row[t])
        if score > 0:
            scored.append((score, key))
    return [key for _s, key in sorted(scored, key=lambda x: (-x[0], x[1]))[:limit]]


@dataclass(frozen=True)
class Found:
    passages: list[Passage]
    indexed: int
    pending: int
    notes: tuple[str, ...]  # what did not take part: "no_meaning", "rerank_failed", "too_long"


def search(repo: DHRARepo, query: str, *, embedder: Embedder | None = None, reranker: Reranker | None = None,
           source_id: str = "", limit: int = 15) -> Found:
    texts = _current_texts(repo)
    if source_id:
        items = repo.projection().items
        texts = {r: v for r, v in texts.items() if items[v[0]].acquisition.source_id == source_id}
    repo.log_tool_invocation(tool="hybrid_search", purpose="candidate_search", parameters={
        "query": query, "source_id": source_id, "reranker": reranker.config.model if reranker else ""})
    ranks: dict[tuple[str, int, int], dict[str, int]] = {}
    for position, key in enumerate(by_words(texts, query, POOL)):
        ranks.setdefault(key, {})["words"] = position + 1
    notes, indexed, pending = [], 0, 0
    if embedder is not None:
        try:
            near = search_by_meaning(repo, embedder, query, limit=POOL)
            indexed, pending = near.indexed, near.pending
            for position, p in enumerate(q for q in near.passages if q.locator.rep_id in texts):
                ranks.setdefault((p.locator.rep_id, p.locator.start, p.locator.end), {})["meaning"] = position + 1
        except SemanticError:
            notes.append("no_meaning")
    else:
        notes.append("no_meaning")
    fused = sorted(ranks, key=lambda k: (-sum(1 / (RRF + r) for r in ranks[k].values()), k))
    picked: list[tuple[str, int, int]] = []
    for key in fused:  # overlapping windows of one text count once
        if not any(key[0] == r and key[1] < e and s < key[2] for r, s, e in picked):
            picked.append(key)
        if len(picked) >= (POOL if reranker else limit):
            break

    passages = []
    for rep_id, start, end in picked:
        item_id, text = texts[rep_id]
        how = ", ".join(f"{name} #{rank}" for name, rank in sorted(ranks[(rep_id, start, end)].items()))
        page = page_of(text, start)
        passages.append(Passage(locator=Locator(item_id=item_id, rep_id=rep_id, start=start, end=end), text=text[start:end],
                                score=sum(1 / (RRF + r) for r in ranks[(rep_id, start, end)].values()),
                                rationale=f"candidate ({how})" + (f", page {page}" if page else "")))
    if reranker and passages:
        where, by_item = labels.destination(getattr(reranker.config, "base_url", "")), labels.item_labels(repo)
        # the query goes to the reranker too: one that quotes material classified for another destination stays here
        query_ok = labels.allowed(labels.label_of_text(repo, query), where)
        if not query_ok:
            notes.append("rerank_blocked")
        fitting = [p for p in passages if query_ok and reranker.fits(query, p.text) and labels.allowed(by_item.get(p.locator.item_id, ""), where)]
        others = [p for p in passages if p not in fitting]
        try:
            scores = reranker.scores(query, [p.text for p in fitting]) if fitting else []
            repo.log_model_invocation(model=reranker.config.model, purpose="rerank", prompt_sha256=_sha(query),
                                      parameters={"passages": len(fitting), "too_long": len(others)})
            ordered = sorted(zip(scores, fitting), key=lambda x: -x[0])
            passages = [replace(p, score=s, rationale=f"{p.rationale}; reranked ({reranker.config.model}, {s:.2f})") for s, p in ordered]
            passages += [replace(p, rationale=f"{p.rationale}; not sent to the reranker (too long or classified)") for p in others]
            if others:
                notes.append("too_long")
        except RerankError:
            notes.append("rerank_failed")
    return Found(passages[:limit], indexed, pending, tuple(notes))


def _sha(text: str) -> str:
    import hashlib

    return hashlib.sha256(text.encode("utf-8")).hexdigest()
