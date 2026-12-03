"""Literature review workspace (Master 37): screening with recorded reasons and
an evidence matrix. Deterministic bookkeeping of the researcher's own
judgements; nothing here is written by a model.

A note says what it rests on. "full_text" is only accepted with a locator
into a source of the corpus, so a finding can not be passed off as read in
the publication when only its catalogue entry or abstract was.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass

from dhra.discovery.model import Record
from dhra.discovery.saved import saved
from dhra.models import Locator
from dhra.repo import DHRARepo

DECISIONS = ("undecided", "include", "exclude")
FIELDS = ("finding", "method", "limitation", "disagreement", "question", "note")
BASES = ("metadata", "abstract", "full_text")
MAX_CHARS = 4000


@dataclass(frozen=True)
class Note:
    field: str
    text: str
    basis: str
    locator: str = ""  # item_id,rep_id,start,end
    quote: str = ""  # the passage at the locator
    actor: str = ""


@dataclass(frozen=True)
class Entry:
    record: Record
    decision: str = "undecided"
    reason: str = ""
    topic: str = ""
    notes: tuple[Note, ...] = ()


def _bounded(value: str, what: str) -> str:
    value = value.strip()
    if len(value) > MAX_CHARS:
        raise ValueError(f"{what} is limited to {MAX_CHARS} characters.")
    return value


def _known(repo: DHRARepo, record_id: str) -> None:
    if record_id not in {r.record_id for r in saved(repo)}:
        raise ValueError("That publication is not on the reading list.")


def set_criteria(repo: DHRARepo, text: str, *, actor: str) -> None:
    repo.events.append("review.criteria_set", text=_bounded(text, "The criteria"), actor=actor)


def screen(repo: DHRARepo, record_id: str, decision: str, *, reason: str = "", topic: str = "", actor: str) -> None:
    _known(repo, record_id)
    reason, topic = _bounded(reason, "The reason"), _bounded(topic, "The topic")
    if decision not in DECISIONS:
        raise ValueError("unknown decision")
    if decision == "exclude" and not reason:
        raise ValueError("An exclusion needs its reason.")
    repo.events.append("review.screened", record_id=record_id, decision=decision, reason=reason, topic=topic, actor=actor)


def add_note(repo: DHRARepo, record_id: str, *, field: str, text: str, basis: str, locator: str = "", actor: str) -> None:
    _known(repo, record_id)
    text = _bounded(text, "A note")
    if field not in FIELDS or basis not in BASES or not text:
        raise ValueError("A note needs a field, a basis and a text.")
    locator, quote = locator.strip(), ""
    if basis == "full_text":
        try:
            item_id, rep_id, start, end = (p.strip() for p in locator.split(","))
            found = Locator(item_id, rep_id, int(start), int(end))
            quote = repo.resolve(found).text
        except ValueError as exc:
            raise ValueError("A full-text note needs the supporting passage: item_id,rep_id,start,end") from exc
        locator = f"{item_id},{rep_id},{found.start},{found.end}"
    else:
        locator = ""
    repo.events.append("review.noted", record_id=record_id, field=field, text=text, basis=basis, locator=locator,
                       item_id=locator.split(",")[0] if locator else None, quote=quote[:MAX_CHARS], actor=actor)


def review(repo: DHRARepo) -> tuple[str, list[Entry]]:
    """(criteria, entries for everything on the reading list)"""
    criteria = ""
    screened: dict[str, dict] = {}
    notes: dict[str, list[Note]] = {}
    for e in repo.events.read_all():
        if e["type"] == "review.criteria_set":
            criteria = e["text"]
        elif e["type"] == "review.screened":
            screened[e["record_id"]] = e
        elif e["type"] == "review.noted":
            notes.setdefault(e["record_id"], []).append(
                Note(e["field"], e["text"], e["basis"], e.get("locator", ""), e.get("quote", ""), e.get("actor", "")))
    entries = []
    for record in saved(repo):
        s = screened.get(record.record_id, {})
        entries.append(Entry(record, s.get("decision", "undecided"), s.get("reason", ""), s.get("topic", ""),
                             tuple(notes.get(record.record_id, ()))))
    return criteria, entries


def matrix_csv(repo: DHRARepo) -> str:
    def cell(value: str) -> str:
        return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["title", "year", "doi", "decision", "reason", "topic", "field", "note", "basis", "locator", "passage"])
    for e in review(repo)[1]:
        head = [e.record.title, str(e.record.year or ""), e.record.doi, e.decision, e.reason, e.topic]
        for n in e.notes or (Note("", "", ""),):
            writer.writerow(map(cell, [*head, n.field, n.text, n.basis, n.locator, n.quote]))
    return out.getvalue()


def report_markdown(repo: DHRARepo) -> str:
    def line(value: str) -> str:
        value = " ".join(value.split())
        return "".join("\\" + c if c in "\\`*_[]<>#|" else c for c in value)

    criteria, entries = review(repo)
    queries = [e for e in repo.events.read_all() if e["type"] == "tool.invoked" and e.get("tool") == "literature_search"]
    parts = ["# Literature review", "", f"Corpus version {repo.corpus_version().manifest_hash[:12]}.", "",
             "## Inclusion and exclusion criteria", "", line(criteria) or "None recorded.", "", "## Searches run", ""]
    parts += [f"- {q['ts'][:19]} {line(q['parameters'].get('provider', ''))}: {line(q['parameters'].get('query', ''))}" for q in queries] or ["None."]
    for decision, heading in (("include", "Included"), ("exclude", "Excluded"), ("undecided", "Not yet screened")):
        chosen = [e for e in entries if e.decision == decision]
        parts += ["", f"## {heading} ({len(chosen)})", ""]
        for e in chosen:
            r = e.record
            parts.append(f"- {line('; '.join(r.authors))} ({r.year or 'n.d.'}). {line(r.title)}. {line(r.doi)}")
            if e.reason:
                parts.append(f"  - Reason: {line(e.reason)}")
            if e.topic:
                parts.append(f"  - Topic: {line(e.topic)}")
            for n in e.notes:
                parts.append(f"  - {n.field} (read: {n.basis.replace('_', ' ')}): {line(n.text)}")
                if n.locator:
                    parts.append(f"    - Passage [{line(n.locator)}]: \"{line(n.quote)}\"")
    parts += ["", "Coverage is limited to the searches listed; absence here says nothing about the literature as a whole.", ""]
    return "\n".join(parts)
