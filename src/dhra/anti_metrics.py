"""Build spec 13.4: recorded, never optimised. All of them are derived from the
event log; a session is a run of events with no gap longer than 30 minutes."""

from __future__ import annotations

from datetime import datetime, timedelta
from statistics import mean

from dhra.repo import DHRARepo

GAP = timedelta(minutes=30)
_ANSWERS = ("model.completed", "claim.assessed")


def _complication(e: dict) -> bool:
    return e["type"] == "descent.proposed" or (e["type"] == "claim.assessed" and e["status"] in ("E4", "E6"))


def compute(repo: DHRARepo) -> dict:
    sessions: list[list[dict]] = []
    last = None
    for e in repo.events.read_all():
        at = datetime.fromisoformat(e["ts"])
        if last is None or at - last > GAP:
            sessions.append([])
        sessions[-1].append(e)
        last = at
    rows = []
    for events in sessions:
        began = datetime.fromisoformat(events[0]["ts"])
        asked = next((e for e in events if e["type"] == "tool.invoked"), None)
        answered = asked and next((e for e in events if e["seq"] > asked["seq"] and e["type"] in _ANSWERS), None)
        rows.append({
            "began": events[0]["ts"],
            "length_s": int((datetime.fromisoformat(events[-1]["ts"]) - began).total_seconds()),
            "time_to_first_answer_s": int((datetime.fromisoformat(answered["ts"]) - datetime.fromisoformat(asked["ts"])).total_seconds())
            if answered else None,
            "documents_processed": len({e["item_id"] for e in events if e["type"] == "representation.created"}),
            "approved": sum(e["type"] == "draft.approved" for e in events),
            "rejected": sum(e["type"] == "draft.rejected" for e in events),
            "complications": sum(map(_complication, events)),
        })
    decided = sum(r["approved"] + r["rejected"] for r in rows)
    return {"sessions": rows, "agreement_rate": round(sum(r["approved"] for r in rows) / decided, 3) if decided else None,
            "warning": _warning(rows)}


def _warning(rows: list[dict]) -> bool:
    """True when answers came faster in the later half while fewer complications surfaced."""
    answered = [r for r in rows if r["time_to_first_answer_s"] is not None]
    if len(answered) < 4:
        return False
    half = len(answered) // 2
    early, late = answered[:half], answered[-half:]
    return (mean(r["time_to_first_answer_s"] for r in late) < mean(r["time_to_first_answer_s"] for r in early)
            and mean(r["complications"] for r in late) < mean(r["complications"] for r in early))
