"""The researcher's reading list of catalogue records, kept in the event log."""

from __future__ import annotations

from dhra.discovery.model import Record
from dhra.repo import DHRARepo


def save(repo: DHRARepo, record: Record, *, actor: str) -> None:
    repo.events.append("bibliography.saved", record_id=record.record_id, record=record.to_dict(), actor=actor)


def remove(repo: DHRARepo, record_id: str, *, actor: str) -> None:
    repo.events.append("bibliography.removed", record_id=record_id, actor=actor)


def saved(repo: DHRARepo) -> list[Record]:
    records: dict[str, Record] = {}
    for event in repo.events.read_all():
        if event["type"] == "bibliography.saved":
            records[event["record_id"]] = Record.from_dict(event["record"])
        elif event["type"] == "bibliography.removed":
            records.pop(event["record_id"], None)
    return list(records.values())
