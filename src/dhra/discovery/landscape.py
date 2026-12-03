"""What the reading list covers and what it lacks (Master 38). Every figure is
about the records collected here, never about the scholarship as a whole."""

from __future__ import annotations

from collections import Counter

from dhra.discovery.review import review
from dhra.repo import DHRARepo


def landscape(repo: DHRARepo) -> dict:
    entries = review(repo)[1]
    records = [e.record for e in entries]
    events = list(repo.events.read_all())
    asked = Counter(e["parameters"].get("provider", "") for e in events
                    if e["type"] == "tool.invoked" and e.get("tool") == "literature_search")
    failed = Counter(e.get("source_id", "") for e in events
                     if e["type"] == "access.failed" and str(e.get("reason", "")).startswith("literature search"))
    return {
        "total": len(records),
        "languages": Counter(r.language[:2].lower() or "?" for r in records).most_common(),
        "decades": sorted(Counter(f"{r.year // 10 * 10}s" if r.year else "?" for r in records).items()),
        "types": Counter(r.type for r in records).most_common(),
        "decisions": Counter(e.decision for e in entries).most_common(),
        "searched": sorted((name, n, failed.get(name, 0)) for name, n in asked.items()),
    }
