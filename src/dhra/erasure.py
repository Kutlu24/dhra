"""Deleting a user's data for good.

Everything else in DHRA is append-only and reversible (an exclusion hides a
source, it does not destroy it). A person's right to have uploaded data
deleted is the deliberate exception: here the events carrying the content are
removed from events.jsonl and the uploaded bytes are removed from disk. Only
a content-free tombstone stays.

What goes with a source: its file, every transcription, assertions and
annotations about it, every claim that ever cited it (a claim cannot stand on
deleted evidence), and any other event that names its ids, such as a draft.
Not traceable, and therefore not removed automatically: text a language model
wrote that quotes a source without naming it -- `erase_drafts` removes all
drafts. Backups made by the operator are outside this module.
"""

from __future__ import annotations

import json

from dhra.repo import DHRARepo

_CITATION_FIELDS = ("supporting", "contradicting", "negating")


def claims_citing(events: list[dict], item_id: str) -> set[str]:
    """Claims that cite the source, or whose assessment rests on it without
    citing it: a collapsed reprint, or a source named in an independence judgement."""
    return {
        e["claim_id"]
        for e in events
        if e["type"] == "claim.assessed" and (
            any(loc["item_id"] == item_id for f in _CITATION_FIELDS for loc in e.get(f) or [])
            or item_id in (e.get("basis") or {}).get("items", []))
    }


def claims_touching(events: list[dict], item_ids: set[str]) -> set[str]:
    """Claims that cite one of these sources, and every inference resting on such a
    claim: its wording, and notes about it, may repeat what the source says."""
    found = {c for item_id in item_ids for c in claims_citing(events, item_id)}
    while True:
        more = {e["claim_id"] for e in events if e["type"] == "claim.assessed" and e["claim_id"] not in found
                and any(p.startswith("claim:") and p[6:] in found for p in e.get("premises") or [])}
        if not more:
            return found
        found |= more


def erase_item(repo: DHRARepo, *, item_id: str, actor: str) -> bool:
    """False if this store has no such item."""
    if not any(e["type"] == "item.acquired" and e["item_id"] == item_id for e in repo.events.read_all()):
        return False

    def select(events: list[dict]) -> set[int]:
        # generated ids (item, transcription, assertion): any event mentioning one of them goes
        ids = {item_id}
        ids |= {e["rep_id"] for e in events if e["type"] == "representation.created" and e["item_id"] == item_id}
        ids |= {e["assertion_id"] for e in events if e["type"] == "assertion.added" and e["subject_item_id"] == item_id}
        ids |= {e["judgement_id"] for e in events if e["type"] == "independence.asserted" and item_id in e["item_ids"]}
        # claim ids are chosen by people and may be as short as "c1": compared exactly, never searched for in text
        claims = claims_citing(events, item_id)
        notes = {
            e["annotation_id"]
            for e in events
            if e["type"] == "annotation.added"
            and ((e["target_type"] == "claim" and e["target_id"] in claims) or e["target_id"] in ids)
        }
        # a deck states the claim's wording: it goes with the claim
        decks = {e["draft_id"] for e in events if e["type"] == "draft.created" and claims & set(e.get("depends_on") or [])}
        ids |= decks
        doomed = set()
        for e in events:
            if e.get("claim_id") in claims or e.get("annotation_id") in notes:
                doomed.add(e["seq"])
            elif e["type"] != "item.erased" and any(i in json.dumps(e, ensure_ascii=False) for i in ids):
                doomed.add(e["seq"])
        return doomed

    affected = len(claims_citing(list(repo.events.read_all()), item_id))
    removed = repo.events.erase(select, "item.erased", item_id=item_id, actor=actor, affected_claims=affected)
    still_used = {e["blob_sha256"] for e in repo.events.read_all() if e["type"] == "item.acquired"}
    for e in removed:
        if e["type"] == "item.acquired" and e["blob_sha256"] not in still_used:
            repo.blobs.delete(e["blob_sha256"])
    from dhra.voyant_export import purge_erased
    purge_erased(repo)  # text packages made earlier for external tools
    (repo.root / "derived.db").unlink(missing_ok=True)  # a rebuildable copy that would still hold the text
    for name in ("fts.db", "vectors.db"):  # likewise: search indexes over the erased text
        (repo.root / "index" / name).unlink(missing_ok=True)
    return True


def erase_drafts(repo: DHRARepo, *, actor: str) -> int:
    """Removes every model-written draft. Returns how many there were."""
    removed = repo.events.erase(
        lambda events: {e["seq"] for e in events if e["type"].startswith("draft.")}, "drafts.erased", actor=actor
    )
    return sum(1 for e in removed if e["type"] == "draft.created")
