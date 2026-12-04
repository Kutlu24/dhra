"""What has to be looked at again after the corpus changed (build spec 5.2, addendum A2-6).

Nothing here changes a status. A flag is computed from the event log and goes
away only through an event with an actor: a new assessment of the claim, or a
recorded resolution (`review.resolved`).
"""

from __future__ import annotations

from dhra.repo import DHRARepo

_CHANGES = {"item.excluded": "a source was excluded", "item.restored": "a source was restored",
            "representation.created": "a source was transcribed again"}


def needs_review(repo: DHRARepo) -> dict[str, dict[str, list[str]]]:
    """{"claims": {claim_id: [reasons]}, "drafts": {draft_id: [reasons]}}"""
    events = list(repo.events.read_all())
    assessed: dict[str, dict] = {}
    resolved: dict[str, int] = {}
    drafts: dict[str, dict] = {}
    for e in events:
        if e["type"] == "claim.assessed":
            assessed[e["claim_id"]] = e
        elif e["type"] == "review.resolved":
            resolved[f"{e['target_type']}:{e['target_id']}"] = e["seq"]
        elif e["type"] == "draft.created":
            drafts[e["draft_id"]] = e

    claims: dict[str, list[str]] = {}
    changed_at: dict[str, int] = {c: e["seq"] for c, e in assessed.items()}  # when a claim last moved under its dependants
    for claim_id, e in assessed.items():
        items = {l["item_id"] for f in ("supporting", "contradicting", "negating") for l in e.get(f) or []}
        items |= set((e.get("basis") or {}).get("items", []))
        since = max(e["seq"], resolved.get(f"claim:{claim_id}", 0))
        for change in events:
            if change["seq"] > since and change["type"] in _CHANGES and change.get("item_id") in items:
                claims.setdefault(claim_id, []).append(f"{_CHANGES[change['type']]}: {change['item_id']}")
                changed_at[claim_id] = max(changed_at[claim_id], change["seq"])
    for claim_id in repo.claims_needing_reassessment():
        if resolved.get(f"claim:{claim_id}", 0) < assessed[claim_id]["seq"]:
            claims.setdefault(claim_id, []).append("corroborated without a standing independence judgement")

    def stale(depends_on: list[str], since: int) -> list[str]:
        reasons = []
        for premise in depends_on:
            if premise not in assessed:
                if since < erased_at:
                    reasons.append(f"claim {premise} no longer exists (erased)")
            elif premise in claims:
                reasons.append(f"claim {premise} needs review")
            elif changed_at[premise] > since:
                reasons.append(f"claim {premise} was assessed again")
        return reasons

    erased_at = max((e["seq"] for e in events if e["type"] == "item.erased"), default=0)
    for _ in range(len(assessed)):  # inferences resting on inferences
        grew = False
        for claim_id, e in assessed.items():
            premises = [p[6:] for p in e.get("premises") or [] if p.startswith("claim:")]
            since = max(e["seq"], resolved.get(f"claim:{claim_id}", 0))
            new = [r for r in stale(premises, since) if r not in claims.get(claim_id, [])]
            if new:
                claims.setdefault(claim_id, []).extend(new)
                grew = True
        if not grew:
            break

    flagged = {}
    for draft_id, e in drafts.items():
        reasons = stale(e.get("depends_on") or [], max(e["seq"], resolved.get(f"draft:{draft_id}", 0)))
        if reasons:
            flagged[draft_id] = reasons
    return {"claims": claims, "drafts": flagged}


def resolve(repo: DHRARepo, *, target_type: str, target_id: str, note: str, actor: str) -> None:
    if target_type not in ("claim", "draft") or target_id not in needs_review(repo)[target_type + "s"]:
        raise ValueError("Nothing is flagged under that id.")
    if not note.strip():
        raise ValueError("Say what you checked.")
    repo.events.append("review.resolved", target_type=target_type, target_id=target_id, resolution=note.strip()[:4000], actor=actor)
