"""Data classification per source (addendum A2-12, build spec 9.3).

A label is set on an item or one of its representations, as an event. Passages,
claims, drafts and exports take the most restrictive label of their inputs. A
source without a label is not restricted by this module (existing corpora keep
working); label sensitive material before using a model on it.

Limits of the content check: it recognises locators, ids passed by the caller
and runs of at least 40 characters of a labelled text (shorter texts as a
whole). A translation or paraphrase typed back in by a person is not recognised.
"""

from __future__ import annotations

import os
from urllib.parse import urlparse

from dhra.institution import institutional

LABELS = ("public", "licensed", "personal", "restricted", "community-protocol")  # least to most restrictive
RESTRICTED_ZONE = ("restricted", "community-protocol")  # kept out of exports, sharing and aggregates unless unlocked
_WINDOW, _STEP, _SHORTEST = 40, 20, 12


def rank(label: str) -> int:
    return LABELS.index(label) if label in LABELS else -1


def most_restrictive(labels) -> str:
    return max((l for l in labels if l), key=rank, default="")


def _state(repo) -> tuple[dict[str, str], set[str]]:
    """({target_id: label}, unlocked item ids)"""
    labels, unlocked = {}, set()
    for e in repo.events.read_all():
        if e["type"] == "classification.set":
            labels[e["target_id"]] = e["label"]
        elif e["type"] == "restriction.unlocked":
            unlocked.add(e["item_id"])
        elif e["type"] == "restriction.locked":
            unlocked.discard(e["item_id"])
    return labels, unlocked


def item_labels(repo) -> dict[str, str]:
    """{item_id: label} for every source that has one, its representations included."""
    labels, _ = _state(repo)
    if not labels:
        return {}
    projection = repo.projection()
    found = {}
    for item_id in projection.items:
        label = most_restrictive([labels.get(item_id, ""), *(labels.get(r, "") for r in projection.reps_by_item.get(item_id, []))])
        if label:
            found[item_id] = label
    return found


def claim_labels(repo) -> dict[str, str]:
    by_item = item_labels(repo)
    if not by_item:
        return {}
    claims = repo.projection().claims
    found: dict[str, str] = {}

    def of(claim_id: str, seen: frozenset) -> str:
        claim = claims.get(claim_id)
        if claim is None or claim_id in seen:
            return ""
        inputs = [by_item.get(l.item_id, "") for l in (*claim.supporting, *claim.contradicting, *claim.negating)]
        inputs += [of(p[6:], seen | {claim_id}) for p in claim.premises if p.startswith("claim:")]
        return most_restrictive(inputs)

    for claim_id in claims:
        if label := of(claim_id, frozenset()):
            found[claim_id] = label
    return found


def set_label(repo, *, target_id: str, label: str, actor: str, justification: str = "") -> None:
    if label not in LABELS:
        raise ValueError(f"Labels are: {', '.join(LABELS)}.")
    projection = repo.projection()
    if target_id not in projection.items and target_id not in projection.representations:
        raise ValueError("No source or transcription has that id.")
    previous = _state(repo)[0].get(target_id, "")
    if rank(label) < rank(previous) and not justification.strip():
        raise ValueError("Say why a less restrictive label is right.")
    repo.events.append("classification.set", target_id=target_id, label=label, justification=justification.strip()[:4000], actor=actor)


def unlock(repo, *, item_id: str, actor: str, justification: str) -> None:
    if item_labels(repo).get(item_id) not in RESTRICTED_ZONE:
        raise ValueError("Only a restricted source can be unlocked.")
    if not justification.strip():
        raise ValueError("Unlocking needs a recorded justification.")
    repo.events.append("restriction.unlocked", item_id=item_id, justification=justification.strip()[:4000], actor=actor)


def lock(repo, *, item_id: str, actor: str) -> None:
    repo.events.append("restriction.locked", item_id=item_id, actor=actor)


def locked_items(repo) -> set[str]:
    _, unlocked = _state(repo)
    return {i for i, label in item_labels(repo).items() if label in RESTRICTED_ZONE} - unlocked


def destination(base_url: str = "", location: str = "") -> str:
    """"local", "institutional" or "external"."""
    host = (urlparse(base_url or "").hostname or "").lower()
    if host in ("localhost", "127.0.0.1", "::1"):
        return "local"
    return "institutional" if institutional(base_url, location) else "external"


def allowed(label: str, where: str) -> bool:
    if not label or where == "local":
        return True
    default = "public,licensed,personal,restricted" if where == "institutional" else "public"
    name = "DHRA_INSTITUTIONAL_LABELS" if where == "institutional" else "DHRA_EXTERNAL_LABELS"
    return label in [x.strip() for x in (os.environ.get(name) or default).split(",")]


def _flat(text: str) -> str:
    return " ".join(text.split()).casefold()


def _quotes(prompt: str, text: str) -> bool:
    text = _flat(text)
    if len(text) <= _WINDOW:
        return len(text) >= _SHORTEST and text in prompt
    starts = [*range(0, len(text) - _WINDOW, _STEP), len(text) - _WINDOW]
    return any(text[s:s + _WINDOW] in prompt for s in starts)


def label_of_text(repo, content: str, item_ids: tuple[str, ...] = ()) -> str:
    """The most restrictive label among the sources and claims that `content` carries."""
    by_item = item_labels(repo)
    if not by_item:
        return ""
    prompt, projection = _flat(content), repo.projection()
    found = [by_item.get(i, "") for i in item_ids]
    for item_id, label in by_item.items():
        reps = projection.reps_by_item.get(item_id, [])
        if f"{item_id}/".casefold() in prompt or any(_quotes(prompt, projection.representations[r].text) for r in reps):
            found.append(label)
    for claim_id, label in claim_labels(repo).items():
        if _quotes(prompt, projection.claims[claim_id].claim_text):
            found.append(label)
    return most_restrictive(found)
