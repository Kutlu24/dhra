"""Offline replay of the event log, and what "the same" means.

`replay_summary` folds a fixed event sequence into a structured summary. Two replays of the same sequence must give an
equal summary. Compared: for every claim and every one of its assessments, in log order: status, claim text, the passages
with their roles and exact places, the recorded rule and judgement ids, the premises, the removal reason; plus the corpus
scope id (content, not sequence number), the active exclusions and the standing independence judgements.

Left out on purpose, and why: timestamps and `seq` (they say when, not what), run and draft ids and run durations
(generated per run), free model text and model invocation records (a model may word the same thing differently), and
the corpus manifest hash (it contains the sequence number). The order of events is not left out: it is part of the input.

`rebuild_matches_rerun` is a different question. Rebuilding reads the recorded assessment back from the log. Re-running
applies today's deterministic rules to the recorded evidence sets. Where a recorded decision cannot be re-run from its
record (an inference, or an independence outcome whose inputs are not in the record) the answer is "not verifiable",
never "matches".
"""

from __future__ import annotations

from dhra.corpus import corpus_version_from_projection, scope_id
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.status import Status, assess_claim
from dhra.store.projection import fold

NOT_VERIFIABLE = "not verifiable"


def _places(event: dict) -> list[list]:
    return sorted([role, loc["item_id"], loc["rep_id"], loc["start"], loc["end"], loc.get("page")]
                  for role in ("supporting", "contradicting", "negating") for loc in event.get(role) or [])


def replay_summary(events: list[dict]) -> dict:
    projection = fold(list(events))
    claims: dict[str, list[dict]] = {}
    for e in events:
        if e["type"] != "claim.assessed":
            continue
        basis = e.get("basis") if isinstance(e.get("basis"), dict) else {}
        claims.setdefault(e["claim_id"], []).append({
            "status": e["status"], "claim_text": e["claim_text"], "places": _places(e),
            "rule": basis.get("rule"), "judgements": sorted(basis.get("judgements") or []),
            "premises": list(e.get("premises") or []), "removal_reason": e.get("removal_reason"),
        })
    withdrawn = {e["judgement_id"] for e in events if e["type"] == "independence.withdrawn"}
    return {
        "claims": claims,
        "scope": scope_id(corpus_version_from_projection(projection)),
        "exclusions": sorted((i, x.reason.value) for i, x in projection.active_exclusions.items()),
        "judgements": sorted((e["judgement_id"], tuple(sorted(e["item_ids"]))) for e in events
                             if e["type"] == "independence.asserted" and e["judgement_id"] not in withdrawn),
    }


def rebuild_matches_rerun(repo: DHRARepo) -> dict[str, str]:
    """{claim_id: "matches" | "differs" | "not verifiable"} for the latest assessment of each claim."""
    events = list(repo.events.read_all())
    latest = {e["claim_id"]: e for e in events if e["type"] == "claim.assessed"}
    out = {}
    for claim_id, e in sorted(latest.items()):
        several = len({loc["item_id"] for loc in e.get("supporting") or []}) > 1
        if e.get("premises") or e.get("about_literature") or e["status"] in (Status.CORROBORATED.value, Status.ATTESTED.value) or (
                several and e["status"] == Status.SINGLE_WITNESS.value):
            out[claim_id] = NOT_VERIFIABLE  # the independence inputs behind E1/E2, or E5 over several sources, are not in the record as such
            continue
        locs = lambda f: [Locator(**{k: v for k, v in loc.items()}) for loc in e.get(f) or []]
        again = assess_claim(claim_id=claim_id, claim_text=e["claim_text"], corpus_version=e["corpus_version"],
                             supporting=locs("supporting"), contradicting=locs("contradicting"), negating=locs("negating"),
                             out_of_scope=e["status"] == Status.OUT_OF_SCOPE.value,
                             search_scope=e["note"] if e["status"] == Status.UNSUPPORTED.value else "")
        out[claim_id] = "matches" if again.status.value == e["status"] else "differs"
    return out
