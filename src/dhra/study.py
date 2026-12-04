"""Tools for the educator study (addendum A2-19). Off unless DHRA_STUDY_ENABLED=1,
which must not be set for real participants before the ethics determination.

The seeded-error specification is a file kept sealed outside the repository:
[{"id", "kind", "find", "replace"}] or {"id", "kind", "append"}. Kinds:
unsupported_assertion, misattributed_quotation, status_inflation, missing_reference."""

from __future__ import annotations

import hashlib
import hmac
import os
import re

KINDS = ("unsupported_assertion", "misattributed_quotation", "status_inflation", "missing_reference")
ARMS = ("D0", "D1")  # D0: current teaching functions; D1: with status preservation


class StudyDisabled(RuntimeError):
    pass


def _enabled() -> None:
    if os.environ.get("DHRA_STUDY_ENABLED") != "1":
        raise StudyDisabled("The study tools are switched off (DHRA_STUDY_ENABLED). Do not enable them before the ethics determination.")


def arm() -> str:
    value = os.environ.get("DHRA_STUDY_ARM", "D0")
    if value not in ARMS:
        raise ValueError(f"DHRA_STUDY_ARM must be one of {ARMS}")
    return value


def seed_errors(draft: str, specification: list[dict]) -> tuple[str, list[dict]]:
    """(draft with the errors, what was placed). An error whose anchor is absent is reported as not placed."""
    _enabled()
    placed = []
    for error in specification:
        if error["kind"] not in KINDS:
            raise ValueError(f"unknown error kind {error['kind']!r}")
        if "append" in error:
            added = error["append"]
            draft, ok = f"{draft}\n{added}", True
        else:
            added, ok = error["replace"], error["find"] in draft
            draft = draft.replace(error["find"], added, 1)
        placed.append({"id": error["id"], "kind": error["kind"], "placed": ok, "marker": added})
    return draft, placed


def corrected(approved_text: str, placed: list[dict]) -> list[dict]:
    """Before approval: which placed errors are gone. Literal only; a rewording that keeps the error needs a human coder."""
    _enabled()
    return [{"id": p["id"], "kind": p["kind"], "corrected": p["marker"] not in approved_text} for p in placed if p["placed"]]


def neutral(text: str) -> str:
    """The same plain layout for every condition, for blind rating."""
    _enabled()
    lines = (re.sub(r"^[#>*\-\s]+", "", re.sub(r"\[E[1-8][^\]]*\]\s*", "", l)).strip() for l in text.splitlines())
    return "\n".join(l for l in lines if l and not l.startswith(("WARNING (added by DHRA)", "Claim:", "Built from")))


def edit_log(repo, *, salt: str) -> list[dict]:
    """Draft events with pseudonymous participants; no text."""
    _enabled()
    if len(salt) < 16:
        raise ValueError("use a secret salt of at least 16 characters")
    return [{"participant": hmac.new(salt.encode(), str(e.get("actor", "")).encode(), hashlib.sha256).hexdigest()[:12],
             "task": e.get("task") or "", "event": e["type"], "draft": e.get("draft_id"), "at": e["ts"]}
            for e in repo.events.read_all() if e["type"].startswith("draft.") and e.get("draft_id")]
