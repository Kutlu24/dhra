"""Ease of use, the part that can be built and checked without people: the six first-run steps and where each stands,
the one-screen status summary, and the four-part message.

Not here, and not claimed: the Swiss social security example project (its sources must be real and verifiable, which
needs the network), and any statement that DHRA is easy to use (that needs a trial with at least three people).
"""

from __future__ import annotations

from dhra.discovery import review
from dhra.discovery.saved import saved
from dhra.flow import build_flow
from dhra.repo import DHRARepo

DONE, WAITING, SKIPPED = "done", "waiting", "skipped"
STEPS = ("topic_and_language", "add_sources", "search_and_discover", "screening", "citation_check", "export_and_flow")


def message(what: str, source: str, location: str, next_step: str) -> dict:
    """What happened, which source, which place, what to do next. A technical code can be added as detail, never alone."""
    parts = {"what": what, "source": source, "location": location, "next": next_step}
    if not all(v.strip() for v in parts.values()):
        raise ValueError("A message needs all four parts: what happened, which source, which place, what to do next.")
    return parts


def first_run_steps(repo: DHRARepo, *, topic_chosen: bool = False) -> list[dict]:
    events = list(repo.events.read_all())
    has = lambda *types: any(e["type"] in types for e in events)
    _criteria, entries = review.review(repo)
    undecided = sum(1 for e in entries if e.decision == "undecided")
    checked = has("support.decided", "support.proposed")
    states = {
        "topic_and_language": DONE if topic_chosen else WAITING,
        "add_sources": DONE if repo.projection().items else WAITING,
        "search_and_discover": DONE if has("tool.invoked") and any(
            e["type"] == "tool.invoked" and e.get("tool") in ("search_evidence", "literature_search") for e in events) else WAITING,
        "screening": (WAITING if undecided else DONE) if entries else SKIPPED,
        "citation_check": DONE if checked else WAITING,  # "not assessed" stays visible: waiting is not "no support"
        "export_and_flow": DONE if has("tool.invoked") and repo.projection().items else WAITING,
    }
    return [{"step": s, "state": states[s]} for s in STEPS]


def status_summary(repo: DHRARepo) -> dict:
    """Sources processed, decisions waiting, records rejected: all read from the recorded decisions."""
    flow = build_flow(repo)
    return {"sources_processed": flow["included"] + flow["excluded"]["total"],
            "decisions_waiting": flow["screening"]["undecided"] + flow["screening"]["uncertain"],
            "records_rejected": flow["screening"]["exclude"] + flow["excluded"]["total"]}
