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

DECISIONS = ("undecided", "include", "uncertain", "exclude")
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
    decided_by: str = ""
    history: tuple[dict, ...] = ()  # earlier decisions on this record, oldest first; the last one stands
    suggestion: dict | None = None  # a model's proposal; it never counts as a decision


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
    """A person's decision. Include, uncertain and exclude all need their reason; a record is excluded only by this."""
    _known(repo, record_id)
    reason, topic = _bounded(reason, "The reason"), _bounded(topic, "The topic")
    if decision not in DECISIONS:
        raise ValueError("unknown decision")
    if decision != "undecided" and not reason:
        raise ValueError("A decision needs its reason.")
    if not actor.strip():
        raise ValueError("A decision needs the person who made it.")
    repo.events.append("review.screened", record_id=record_id, decision=decision, reason=reason, topic=topic, actor=actor)


_SUGGEST = ("You help a researcher screen a publication for a literature review. From the metadata only (you have not read "
            "the text), suggest include, uncertain or exclude with a one-sentence reason. Reply with JSON only: "
            '{"suggestion": "include"|"uncertain"|"exclude", "reason": "..."}')


def suggest(repo: DHRARepo, client, record_id: str, *, criteria: str = "") -> dict:
    """A model's proposal from the record's metadata. Recorded apart from decisions; it changes no decision."""
    import json as _json
    import re as _re
    from dhra.llm import DATA_RULE, as_material, log_and_complete
    _known(repo, record_id)
    record = next(r for r in saved(repo) if r.record_id == record_id)
    material = _json.dumps({"title": record.title, "authors": list(record.authors), "year": record.year, "container": record.container,
                            "criteria": criteria or review(repo)[0]}, ensure_ascii=False)
    reply = log_and_complete(client, repo, purpose="screening_suggestion", max_tokens=300, messages=[
        {"role": "system", "content": _SUGGEST + DATA_RULE}, {"role": "user", "content": as_material(material)}])
    match = _re.search(r"\{.*\}", reply, _re.DOTALL)
    try:
        data = _json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    if data.get("suggestion") not in ("include", "uncertain", "exclude") or not isinstance(data.get("reason"), str):
        raise ValueError("The model gave no usable suggestion; screen by hand.")
    reason = data["reason"].strip()[:MAX_CHARS]
    repo.events.append("review.suggested", record_id=record_id, suggestion=data["suggestion"], reason=reason, actor="model")
    return {"suggestion": data["suggestion"], "reason": reason}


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
    earlier: dict[str, list[dict]] = {}
    suggested: dict[str, dict] = {}
    notes: dict[str, list[Note]] = {}
    for e in repo.events.read_all():
        if e["type"] == "review.criteria_set":
            criteria = e["text"]
        elif e["type"] == "review.screened":
            earlier.setdefault(e["record_id"], []).append(e)
            screened[e["record_id"]] = e
        elif e["type"] == "review.suggested":
            suggested[e["record_id"]] = {"suggestion": e["suggestion"], "reason": e["reason"]}
        elif e["type"] == "review.noted":
            notes.setdefault(e["record_id"], []).append(
                Note(e["field"], e["text"], e["basis"], e.get("locator", ""), e.get("quote", ""), e.get("actor", "")))
    entries = []
    for record in saved(repo):
        s = screened.get(record.record_id, {})
        past = tuple({"decision": x["decision"], "reason": x["reason"], "actor": x["actor"]} for x in earlier.get(record.record_id, [])[:-1])
        entries.append(Entry(record, s.get("decision", "undecided"), s.get("reason", ""), s.get("topic", ""),
                             tuple(notes.get(record.record_id, ())), s.get("actor", ""), past, suggested.get(record.record_id)))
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
    for decision, heading in (("include", "Included"), ("exclude", "Excluded"), ("uncertain", "Uncertain"), ("undecided", "Not yet screened")):
        chosen = [e for e in entries if e.decision == decision]
        parts += ["", f"## {heading} ({len(chosen)})", ""]
        for e in chosen:
            r = e.record
            parts.append(f"- {line('; '.join(r.authors))} ({r.year or 'n.d.'}). {line(r.title)}. {line(r.doi)}")
            if e.reason:
                parts.append(f"  - Reason: {line(e.reason)} (decided by {line(e.decided_by)})")
            if e.history:
                parts.append(f"  - Earlier decisions: {line('; '.join(h['decision'] + ' by ' + h['actor'] for h in e.history))}")
            if e.suggestion:
                parts.append(f"  - A model suggested {line(e.suggestion['suggestion'])}; this is not a decision")
            if e.topic:
                parts.append(f"  - Topic: {line(e.topic)}")
            for n in e.notes:
                parts.append(f"  - {n.field} (read: {n.basis.replace('_', ' ')}): {line(n.text)}")
                if n.locator:
                    parts.append(f"    - Passage [{line(n.locator)}]: \"{line(n.quote)}\"")
    parts += ["", "Coverage is limited to the searches listed; absence here says nothing about the literature as a whole.", ""]
    return "\n".join(parts)
