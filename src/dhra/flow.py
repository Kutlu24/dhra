"""One consistent account of the flow from records to inclusion (PRISMA-style counts), derived from the event log.

Every number comes from the log and none depends on sequence numbers. Erased records appear in no count: erasure
removes their events, and the total is computed over the records that exist now.

  identified   = records in the store + access attempts that failed before any record existed
  included     = records in the current corpus version
  excluded     = records with an active exclusion, by reason
  access_issues= failed access attempts (no record was made)
  assessed     = records cited by the latest assessment of at least one claim (an overlap with included/excluded)
  queries      = evidence searches that were run

The check: identified == included + sum(excluded) + access_issues. If the log contradicts itself (an exclusion for a
record that does not exist), no summary is produced and the reason is given.
"""

from __future__ import annotations

from dhra.corpus import corpus_version_from_projection
from dhra.repo import DHRARepo


class FlowInconsistent(ValueError):
    pass


def build_flow(repo: DHRARepo) -> dict:
    events = list(repo.events.read_all())
    projection = repo.projection()
    version = corpus_version_from_projection(projection)
    stray = sorted(set(projection.active_exclusions) - set(projection.items))
    if stray:
        raise FlowInconsistent(f"{len(stray)} exclusion(s) refer to records that do not exist; no summary was produced.")
    by_reason: dict[str, int] = {}
    for excl in projection.active_exclusions.values():
        by_reason[excl.reason.value] = by_reason.get(excl.reason.value, 0) + 1
    access_issues = sum(1 for e in events if e["type"] == "access.failed")
    included, excluded = len(version.item_ids), sum(by_reason.values())
    identified = len(projection.items) + access_issues
    if identified != included + excluded + access_issues:
        raise FlowInconsistent(f"identified {identified} != included {included} + excluded {excluded} + access issues {access_issues}.")
    latest = {}
    for e in events:
        if e["type"] == "claim.assessed":
            latest[e["claim_id"]] = e
    cited = {loc["item_id"] for e in latest.values() for f in ("supporting", "contradicting", "negating") for loc in e.get(f) or []}
    from dhra.discovery import review as literature_review
    entries = literature_review.review(repo)[1]
    screening = {"records": len(entries), "undecided": 0, "include": 0, "uncertain": 0, "exclude": 0, "exclude_by_reason": {}}
    for entry in entries:  # only a person's recorded decision counts; a model's suggestion never does
        screening[entry.decision] += 1
        if entry.decision == "exclude":
            key = " ".join(entry.reason.split())
            screening["exclude_by_reason"][key] = screening["exclude_by_reason"].get(key, 0) + 1
    screening["exclude_by_reason"] = dict(sorted(screening["exclude_by_reason"].items()))
    if screening["records"] != sum(screening[k] for k in ("undecided", "include", "uncertain", "exclude")):
        raise FlowInconsistent("The screening decisions do not add up to the records on the reading list.")
    return {
        "screening": screening,
        "identified": identified,
        "included": included,
        "excluded": {"total": excluded, "by_reason": dict(sorted(by_reason.items()))},
        "access_issues": access_issues,
        "assessed": len(cited & set(projection.items)),
        "queries": sum(1 for e in events if e["type"] == "tool.invoked" and e.get("tool") == "search_evidence"),
    }
