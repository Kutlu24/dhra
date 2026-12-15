"""Miss audit: what a query finds literally, what the hybrid (words and meaning) search finds, and the difference.

The two methods are compared place by place: a literal hit and a hybrid candidate in the same representation whose
character ranges overlap are the same place. The result has four parts: found only literally, found only by the
hybrid search, found by both, and (when both are empty) found by neither.

A difference between the methods says nothing about whether a passage supports or contradicts anything, and no status
is derived from it. An empty result is a statement about this search, not about the sources: it is never worded as
"no evidence". No model is called here beyond what the hybrid search itself uses (an embedding model, if one is given).
"""

from __future__ import annotations

from dhra import hybrid
from dhra.evidence import search as literal_search
from dhra.repo import DHRARepo

STATEMENT = ("A difference between the methods does not mean a passage supports or contradicts a claim. "
             "A search that finds nothing is not evidence that nothing exists.")


def _overlap(a, b) -> bool:
    return a.rep_id == b.rep_id and a.start < b.end and b.start < a.end


def _row(p) -> dict:
    return {"item_id": p.locator.item_id, "rep_id": p.locator.rep_id, "start": p.locator.start, "end": p.locator.end, "text": p.text}


def miss_audit(repo: DHRARepo, query: str, *, embedder=None, reranker=None, limit: int = 15) -> dict:
    literal = [p for p in literal_search(repo, query, limit=limit).evidence]
    found = hybrid.search(repo, query, embedder=embedder, reranker=reranker, limit=limit)
    both, only_literal, only_hybrid = [], [], []
    matched_hybrid: set[int] = set()
    for p in literal:
        near = next((i for i, h in enumerate(found.passages) if _overlap(p.locator, h.locator)), None)
        if near is None:
            only_literal.append(_row(p))
        else:
            matched_hybrid.add(near)
            both.append({"literal": _row(p), "hybrid": _row(found.passages[near])})
    only_hybrid = [_row(h) for i, h in enumerate(found.passages) if i not in matched_hybrid]
    key = lambda r: (r.get("item_id", ""), r.get("rep_id", ""), r.get("start", 0), r.get("end", 0))
    return {
        "query": query,
        "only_literal": sorted(only_literal, key=key),
        "only_hybrid": sorted(only_hybrid, key=key),
        "both": sorted(both, key=lambda r: key(r["literal"])),
        "neither": not literal and not found.passages,
        "difference_count": len(only_literal) + len(only_hybrid),
        "hybrid_notes": list(found.notes),
        "statement": STATEMENT,
    }
