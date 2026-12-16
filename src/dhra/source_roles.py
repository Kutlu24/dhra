"""What a source is *for* here: a role a person records for one source.

A sentence that sounds like a fact can come from a satire, from a report that only repeats another one, from a
secondary summary or from a transcription of something else. The words of the text do not tell which, and DHRA does
not guess from them. A researcher records the role; it is shown wherever the source's passages are shown, so nobody
reads a satire as a witness without having been told. The role is a note for the reader: it changes no status and no
count, and a source without a role is simply not described (it is not "primary").

Events, not edits: the latest `source_role.set` for a source stands, and an empty role takes it back.
"""

from __future__ import annotations

from dataclasses import dataclass

from dhra.repo import DHRARepo

ROLES = ("satire", "repeated_report", "secondary_summary", "transcription")
MAX_NOTE = 1000


@dataclass(frozen=True)
class SourceRole:
    item_id: str
    role: str
    note: str
    actor: str
    ts: str


def set_role(repo: DHRARepo, *, item_id: str, role: str, note: str = "", actor: str) -> None:
    """An empty role takes a recorded role back."""
    role = role.strip()
    if role and role not in ROLES:
        raise ValueError(f"A role is one of: {', '.join(ROLES)}.")
    if item_id not in repo.projection().items:
        raise ValueError("No source has that id.")
    repo.events.append("source_role.set", item_id=item_id, role=role, note=note.strip()[:MAX_NOTE], actor=actor)


def roles(repo: DHRARepo) -> dict[str, SourceRole]:
    """{item_id: its role now}; sources without a role (or whose role was taken back) are absent."""
    current: dict[str, SourceRole] = {}
    for e in repo.events.read_all():
        if e["type"] == "source_role.set":
            if e["role"]:
                current[e["item_id"]] = SourceRole(e["item_id"], e["role"], e.get("note", ""), e.get("actor", ""), e.get("ts", ""))
            else:
                current.pop(e["item_id"], None)
    return current
