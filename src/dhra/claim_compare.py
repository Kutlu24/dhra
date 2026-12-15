"""Why did a claim's assessment change? A read-only comparison of two assessments of one claim.

Nothing here writes an event or assigns a status. The comparison is computed from the event log
and the projection only, and returns a structured, stably ordered dict; the page (`claim_compare.html`)
only renders it.

What is compared, and what is not:

* Evidence: the passages of each assessment, by exact locator `(item_id, rep_id, start, end)`. A passage at the
  same place whose role changed is one `role_changed` entry, not a removal plus an addition. Between different
  representations there is no reliable pairing, so those show as removed and added; no lineage is inferred from
  similar wording.
* Passage text is read from the representation the assessment cited (`rep_id`), never from a newer one. If that
  representation is gone (an erasure), the text is simply not available; it is never rebuilt from old events.
* Reasoning: the rule that was applied, its recorded version, the premises, the independence verdicts, the
  researcher's independence judgements with their grounds, the reason for removing evidence, and the automatic
  note are separate fields. The automatic note is not a researcher's reason. Whatever an old event did not record
  is reported as `"not recorded"`.
"""

from __future__ import annotations

from dhra.needs_review import needs_review
from dhra.repo import DHRARepo

NOT_RECORDED = "not recorded"
ROLES = ("supporting", "contradicting", "negating")
MAX_TEXT = 1200


class CompareError(ValueError):
    """`kind` is "not_found" (no such claim) or "invalid" (an unusable selection)."""

    def __init__(self, message: str, kind: str = "invalid"):
        super().__init__(message)
        self.kind = kind


def list_assessments(repo: DHRARepo, claim_id: str) -> list[dict]:
    """The `claim.assessed` events of this claim, oldest first."""
    return [e for e in repo.events.read_all() if e["type"] == "claim.assessed" and e["claim_id"] == claim_id]


def _short(version: str) -> str:
    return version[:12] if version else ""


def _locators(event: dict) -> dict[tuple, dict]:
    """{(item_id, rep_id, start, end): {"roles": set, "page": ..., "iiif_region": ...}}"""
    found: dict[tuple, dict] = {}
    for role in ROLES:
        for loc in event.get(role) or []:
            key = (loc["item_id"], loc["rep_id"], loc["start"], loc["end"])
            entry = found.setdefault(key, {"roles": set(), "page": loc.get("page"), "iiif_region": loc.get("iiif_region")})
            entry["roles"].add(role)
    return found


def _passage(repo: DHRARepo, projection, key: tuple, entry: dict, role: str) -> dict:
    item_id, rep_id, start, end = key
    rep = projection.representations.get(rep_id)
    available = rep is not None and rep.item_id == item_id and 0 <= start <= end <= len(rep.text)
    text, truncated = None, False
    if available:
        text = rep.text[start:end]
        truncated = len(text) > MAX_TEXT
        text = text[:MAX_TEXT]
    return {
        "locator": {"item_id": item_id, "rep_id": rep_id, "start": start, "end": end,
                    "page": entry["page"], "iiif_region": entry["iiif_region"]},
        "role": role,
        "source_version": rep_id,
        "representation": {"kind": rep.kind, "producer": rep.producer, "producer_version": rep.producer_version} if available else None,
        "available": available,
        "excluded": item_id in projection.active_exclusions,
        "text": text,
        "truncated": truncated,
    }


def _sort_key(p: dict) -> tuple:
    loc = p["locator"]
    return (loc["item_id"], loc["rep_id"], loc["start"], loc["end"], p["role"])


def _judgements(events: list[dict], ids: list[str]) -> list[dict]:
    asserted = {e["judgement_id"]: e for e in events if e["type"] == "independence.asserted"}
    withdrawn = {e["judgement_id"]: e for e in events if e["type"] == "independence.withdrawn"}
    found = []
    for jid in sorted(ids):
        e = asserted.get(jid)
        if e is None:  # erased with its source
            found.append({"judgement_id": jid, "available": False})
            continue
        found.append({"judgement_id": jid, "available": True, "actor": e["actor"], "grounds": e["grounds"],
                      "item_ids": sorted(e["item_ids"]), "withdrawn": jid in withdrawn,
                      "withdrawal_reason": withdrawn[jid]["withdrawal_reason"] if jid in withdrawn else None})
    return found


def _reasoning(event: dict, events: list[dict]) -> dict:
    basis = event.get("basis")
    has_basis = isinstance(basis, dict)
    pairs = (basis or {}).get("pairs") if has_basis else None
    return {
        "rule": (basis or {}).get("rule") or NOT_RECORDED if has_basis else NOT_RECORDED,
        "rule_version": (basis or {}).get("rule_version") or NOT_RECORDED if has_basis else NOT_RECORDED,
        "premises": list(event.get("premises") or []),
        "independence": [{"a": p["a"], "b": p["b"], "verdict": p["verdict"]} for p in pairs] if pairs is not None else NOT_RECORDED,
        "judgements": _judgements(events, (basis or {}).get("judgements") or []) if has_basis and "judgements" in basis else NOT_RECORDED,
        "chains": basis["chains"] if has_basis and "chains" in basis else NOT_RECORDED,
        "removal_reason": event.get("removal_reason") or None,
        "automatic_note": event.get("note") or None,
        "actor": event.get("actor") or NOT_RECORDED,
    }


def _side(event: dict) -> dict:
    return {
        "seq": event["seq"], "ts": event["ts"], "claim_text": event["claim_text"], "status": event["status"],
        "corpus_version": event.get("corpus_version") or NOT_RECORDED, "corpus_version_short": _short(event.get("corpus_version") or ""),
        "scope_note": event["note"] if event["status"] == "E6" else None,
        "representations": sorted({k[1] for k in _locators(event)}),
    }


def _summary(event: dict) -> dict:
    return {"seq": event["seq"], "ts": event["ts"], "status": event["status"], "actor": event.get("actor") or NOT_RECORDED}


def compare_assessments(repo: DHRARepo, claim_id: str, before: int | None = None, after: int | None = None) -> dict:
    """`before` and `after` are event sequence numbers of two assessments of this claim; both, or neither (the last two)."""
    events = list(repo.events.read_all())
    assessed = [e for e in events if e["type"] == "claim.assessed" and e["claim_id"] == claim_id]
    if not assessed:
        raise CompareError("no such claim", "not_found")
    result: dict = {"claim_id": claim_id, "assessments": [_summary(e) for e in assessed],
                    "review_reasons": list(needs_review(repo)["claims"].get(claim_id, []))}
    if (before is None) != (after is None):
        raise CompareError("Give both assessments to compare, or neither.")
    if before is None:
        if len(assessed) < 2:
            return {**result, "state": "single"}
        old, new = assessed[-2], assessed[-1]
    else:
        by_seq = {e["seq"]: e for e in assessed}
        if before not in by_seq or after not in by_seq:
            raise CompareError("That is not an assessment of this claim.")
        if before >= after:
            raise CompareError("The earlier assessment must come first.")
        old, new = by_seq[before], by_seq[after]

    projection = repo.projection()
    old_locs, new_locs = _locators(old), _locators(new)
    added, removed, changed, same = [], [], [], []
    for key in sorted(set(old_locs) | set(new_locs)):
        if key not in old_locs:
            for role in sorted(new_locs[key]["roles"]):
                added.append(_passage(repo, projection, key, new_locs[key], role))
        elif key not in new_locs:
            for role in sorted(old_locs[key]["roles"]):
                removed.append(_passage(repo, projection, key, old_locs[key], role))
        elif old_locs[key]["roles"] != new_locs[key]["roles"]:
            p = _passage(repo, projection, key, new_locs[key], ",".join(sorted(new_locs[key]["roles"])))
            changed.append({**p, "role_before": ",".join(sorted(old_locs[key]["roles"])), "role_after": p["role"]})
        else:
            same.append(_passage(repo, projection, key, new_locs[key], ",".join(sorted(new_locs[key]["roles"]))))
    result.update({
        "state": "compared",
        "before": _side(old), "after": _side(new),
        "status_changed": old["status"] != new["status"],
        "text_changed": old["claim_text"] != new["claim_text"],
        "evidence": {"added": sorted(added, key=_sort_key), "removed": sorted(removed, key=_sort_key),
                     "role_changed": sorted(changed, key=_sort_key), "unchanged": sorted(same, key=_sort_key)},
        "reasoning": {"before": _reasoning(old, events), "after": _reasoning(new, events)},
    })
    return result
