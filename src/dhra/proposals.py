"""Share of model proposals that deterministic checks did not accept, per profile
(addendum A2-20.2)."""

from __future__ import annotations

from dhra.repo import DHRARepo


def rejection_report(repo: DHRARepo) -> list[dict]:
    totals: dict[tuple[str, str], list[int]] = {}
    for e in repo.events.read_all():
        if e["type"] == "proposal.checked":
            row = totals.setdefault((e["profile"], e["purpose"]), [0, 0])
            row[0] += e["proposed"]
            row[1] += e["rejected"]
    return [{"profile": p, "purpose": u, "proposed": n, "rejected": r, "share": round(r / n, 3) if n else None}
            for (p, u), (n, r) in sorted(totals.items())]
