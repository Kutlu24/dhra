"""Scholarly debates (Master 38): the researcher records who holds which
position, and DHRA says what that record does and does not show. Nothing here
judges who is right, and every observation is about the publications collected,
never about the scholarship as a whole."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from dhra.discovery.model import Record, _fold
from dhra.discovery.review import BASES, review
from dhra.repo import DHRARepo
from dhra.ulid import new_ulid

EXPECTED_LANGUAGES = ("en", "de", "fr", "it")


@dataclass(frozen=True)
class Holding:
    record: Record
    basis: str
    note: str
    locator: str = ""
    quote: str = ""


@dataclass
class Debate:
    debate_id: str
    question: str
    positions: dict[str, list[Holding]] = field(default_factory=dict)
    observations: list[tuple[str, str]] = field(default_factory=list)  # (translation key suffix, detail)


def open_debate(repo: DHRARepo, question: str, *, actor: str) -> str:
    question = " ".join(question.split())
    if not question or len(question) > 500:
        raise ValueError("A debate needs a question of at most 500 characters.")
    debate_id = new_ulid()
    repo.events.append("debate.opened", debate_id=debate_id, question=question, actor=actor)
    return debate_id


def add_position(repo: DHRARepo, debate_id: str, *, label: str, record_id: str, basis: str, note: str = "",
                 locator: str = "", actor: str) -> None:
    label, note = " ".join(label.split()), note.strip()
    if debate_id not in {d.debate_id for d in debates(repo)}:
        raise ValueError("No such debate.")
    if not label or len(label) > 200 or len(note) > 2000 or basis not in BASES:
        raise ValueError("A position needs a short name and what you read.")
    if record_id not in {e.record.record_id for e in review(repo)[1]}:
        raise ValueError("That publication is not on the reading list.")
    quote, found = "", ""
    if basis == "full_text":
        from dhra.models import Locator

        try:
            item_id, rep_id, start, end = (p.strip() for p in locator.split(","))
            quote = repo.resolve(Locator(item_id, rep_id, int(start), int(end))).text[:2000]
        except ValueError as exc:
            raise ValueError("A full-text position needs the supporting passage: item_id,rep_id,start,end") from exc
        found = f"{item_id},{rep_id},{int(start)},{int(end)}"
    repo.events.append("debate.position", debate_id=debate_id, label=label, record_id=record_id, basis=basis, note=note,
                       locator=found, item_id=found.split(",")[0] if found else None, quote=quote, actor=actor)


def _observe(debate: Debate) -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []
    holdings = [h for hs in debate.positions.values() for h in hs]
    if len(debate.positions) < 2:
        seen.append(("one_side", ""))
    for label, held in debate.positions.items():
        if len({h.record.record_id for h in held}) > 1:
            shared = set.intersection(*(_names(h.record) for h in _distinct(held)))
            if shared:
                seen.append(("same_author", f"{label}: {', '.join(sorted(shared))}"))
        if held and all(h.basis != "full_text" for h in held):
            seen.append(("unread", label))
    under: dict[str, set[str]] = {}
    for label, held in debate.positions.items():
        for h in held:
            under.setdefault(h.record.title, set()).add(label)
    seen += [("both_sides", title) for title, labels in under.items() if len(labels) > 1]
    languages = {h.record.language[:2].lower() for h in holdings if h.record.language}
    missing = [l for l in EXPECTED_LANGUAGES if l not in languages]
    if holdings and missing:
        seen.append(("languages", ", ".join(missing)))
    years = [h.record.year for h in holdings if h.record.year]
    if years and max(years) - min(years) < 10:
        seen.append(("one_period", f"{min(years)}-{max(years)}"))
    return seen


def _names(record: Record) -> set[str]:
    return {_fold(a) for a in record.authors if _fold(a)}


def _distinct(held: Iterable[Holding]) -> list[Holding]:
    return list({h.record.record_id: h for h in held}.values())


def debates(repo: DHRARepo) -> list[Debate]:
    records = {e.record.record_id: e.record for e in review(repo)[1]}
    found: dict[str, Debate] = {}
    for e in repo.events.read_all():
        if e["type"] == "debate.opened":
            found[e["debate_id"]] = Debate(e["debate_id"], e["question"])
        elif e["type"] == "debate.position" and e["debate_id"] in found and e["record_id"] in records:
            found[e["debate_id"]].positions.setdefault(e["label"], []).append(
                Holding(records[e["record_id"]], e["basis"], e.get("note", ""), e.get("locator", ""), e.get("quote", "")))
    for debate in found.values():
        debate.observations = _observe(debate)
    return list(found.values())
