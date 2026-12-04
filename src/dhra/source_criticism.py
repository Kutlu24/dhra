"""Structured historical source criticism (Master section 5).

Three things are kept apart and are never merged:
- metadata: what a catalogue, tool or person asserts about a source (`dhra.models.Assertion`);
- criticism: a researcher's own assessment, field by field (`criticism.recorded`);
- AI suggestions: proposals that quote the source verbatim and count for nothing
  until a person accepts them (`criticism.proposed`, `criticism.decided`).

Several entries may stand for one field: competing readings are kept side by
side. There is no reliability score, because DHRA has no validated method for one.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from dhra.llm import DATA_RULE, LLMClient, as_material, instruction_warning, log_and_complete
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.ulid import new_ulid

# the list of Master section 5; contradictions between sources come from the claim graph, not from a field
FIELDS = ("authorship", "composition_date", "publication_date", "provenance", "audience", "context", "genre", "institution",
          "perspective", "bias", "source_class", "transmission", "editorial", "translation", "limitations")
SOURCE_CLASSES = ("primary", "secondary", "tertiary", "undetermined")  # relative to a research question: say which
MAX_TEXT = 4000
MAX_MATERIAL = 12000
MAX_PROPOSALS = 20


@dataclass(frozen=True)
class Entry:
    criticism_id: str
    item_id: str
    field: str
    text: str
    grounds: str
    actor: str  # the person who stands for it
    ts: str
    evidence: Locator | None = None
    source_class: str = ""
    model: str = ""  # set when it began as an AI suggestion
    quote: str = ""


@dataclass(frozen=True)
class Suggestion:
    criticism_id: str
    item_id: str
    field: str
    text: str
    quote: str
    evidence: Locator
    model: str
    ts: str
    source_class: str = ""
    instruction_like: bool = False


@dataclass(frozen=True)
class Criticism:
    entries: tuple[Entry, ...]  # standing, by researchers
    open_suggestions: tuple[Suggestion, ...]  # nobody has decided yet
    rejected: int = 0
    withdrawn: int = 0

    def missing(self) -> tuple[str, ...]:
        have = {e.field for e in self.entries}
        return tuple(f for f in FIELDS if f not in have)


def _locator(raw: dict | None) -> Locator | None:
    return Locator(**raw) if raw else None


def _loc_dict(locator: Locator) -> dict:
    return {"item_id": locator.item_id, "rep_id": locator.rep_id, "start": locator.start, "end": locator.end,
            "page": locator.page, "iiif_region": locator.iiif_region}


def of_item(repo: DHRARepo, item_id: str) -> Criticism:
    entries: dict[str, Entry] = {}
    suggestions: dict[str, Suggestion] = {}
    rejected = withdrawn = 0
    for e in repo.events.read_all():
        if e.get("item_id") != item_id or "criticism_id" not in e:
            continue
        key = e["criticism_id"]
        if e["type"] == "criticism.recorded":
            entries[key] = Entry(key, item_id, e["field"], e["text"], e.get("grounds", ""), e["actor"], e["ts"],
                                 _locator(e.get("evidence")), e.get("source_class", ""))
        elif e["type"] == "criticism.proposed":
            suggestions[key] = Suggestion(key, item_id, e["field"], e["text"], e["quote"], _locator(e["evidence"]), e["model"], e["ts"],
                                          e.get("source_class", ""), bool(e.get("instruction_like")))
        elif e["type"] == "criticism.decided" and key in suggestions:
            s = suggestions.pop(key)
            if e["decision"] == "accept":
                entries[key] = Entry(key, item_id, s.field, s.text, e.get("note", ""), e["actor"], e["ts"], s.evidence,
                                     s.source_class, s.model, s.quote)
            else:
                rejected += 1
        elif e["type"] == "criticism.withdrawn" and entries.pop(key, None) is not None:
            withdrawn += 1
    order = {f: n for n, f in enumerate(FIELDS)}
    return Criticism(tuple(sorted(entries.values(), key=lambda x: (order.get(x.field, 99), x.ts))), tuple(suggestions.values()),
                     rejected, withdrawn)


def counts(repo: DHRARepo) -> dict[str, tuple[int, int]]:
    """{item_id: (standing entries, open suggestions)}"""
    items = {e["item_id"] for e in repo.events.read_all() if e["type"].startswith("criticism.")}
    return {i: (len((c := of_item(repo, i)).entries), len(c.open_suggestions)) for i in items}


def _checked(repo: DHRARepo, item_id: str, field: str, text: str, source_class: str) -> tuple[str, str]:
    if item_id not in repo.projection().items:
        raise ValueError("No source has that id.")
    if field not in FIELDS:
        raise ValueError(f"Fields are: {', '.join(FIELDS)}.")
    text = text.strip()
    if field == "source_class":
        if source_class not in SOURCE_CLASSES:
            raise ValueError(f"Choose one of: {', '.join(SOURCE_CLASSES)}.")
        if not text:
            raise ValueError("A source is primary or secondary for a question: say for which, or why it is undetermined.")
    else:
        source_class = ""
    if not text:
        raise ValueError("Write the assessment.")
    if len(text) > MAX_TEXT:
        raise ValueError(f"An entry is limited to {MAX_TEXT} characters.")
    return text, source_class


def record(repo: DHRARepo, *, item_id: str, field: str, text: str, actor: str, grounds: str = "", source_class: str = "",
           evidence: Locator | None = None, task: str | None = None) -> str:
    """A researcher's own assessment."""
    text, source_class = _checked(repo, item_id, field, text, source_class)
    if len(grounds) > MAX_TEXT:
        raise ValueError(f"Grounds are limited to {MAX_TEXT} characters.")
    if evidence is not None:
        repo.resolve(evidence)  # grounds may point to another source, but never to a passage that is not there
    criticism_id = new_ulid()
    repo.events.append("criticism.recorded", criticism_id=criticism_id, item_id=item_id, field=field, text=text,
                       grounds=grounds.strip(), source_class=source_class,
                       evidence=_loc_dict(evidence) if evidence else None, actor=actor, task=task)
    return criticism_id


def withdraw(repo: DHRARepo, *, item_id: str, criticism_id: str, reason: str, actor: str) -> None:
    if criticism_id not in {e.criticism_id for e in of_item(repo, item_id).entries}:
        raise ValueError("No standing entry has that id.")
    if not reason.strip():
        raise ValueError("Say why the entry is withdrawn.")
    repo.events.append("criticism.withdrawn", criticism_id=criticism_id, item_id=item_id, reason=reason.strip()[:MAX_TEXT], actor=actor)


def decide(repo: DHRARepo, *, item_id: str, criticism_id: str, decision: str, actor: str, note: str = "") -> None:
    if criticism_id not in {s.criticism_id for s in of_item(repo, item_id).open_suggestions}:
        raise ValueError("No open suggestion has that id.")
    if decision not in ("accept", "reject"):
        raise ValueError("Accept or reject.")
    repo.events.append("criticism.decided", criticism_id=criticism_id, item_id=item_id, decision=decision,
                       note=note.strip()[:MAX_TEXT], actor=actor)


# --- AI suggestions -----------------------------------------------------------

_SYSTEM = (
    "You help a historian with source criticism. Read one source and suggest observations a historian should check. "
    "Fields: " + ", ".join(FIELDS) + ". Reply with a JSON array only. Each element: "
    '{"field": "...", "text": "one cautious observation", "quote": "words copied exactly from the source that prompt it", '
    '"source_class": "primary|secondary|tertiary|undetermined (only for field source_class)"}. '
    "Do not give scores or ratings of reliability. Do not add facts that the source does not show. "
    "Leave out a field rather than guess." + DATA_RULE
)


def _parse(raw: str) -> list[dict]:
    found = re.search(r"\[.*\]", raw or "", re.DOTALL)
    try:
        value = json.loads(found.group(0)) if found else None
    except json.JSONDecodeError:
        value = None
    if not isinstance(value, list):
        raise ValueError("The model did not answer with a list of suggestions. Nothing was saved.")
    return [v for v in value if isinstance(v, dict)]


def suggest(repo: DHRARepo, client: LLMClient, *, item_id: str, actor: str, task: str | None = None) -> tuple[int, int]:
    """Asks the model about one source. Returns (saved, dropped). A suggestion is
    dropped unless its quotation is found verbatim in the text it was shown."""
    projection = repo.projection()
    reps = [projection.representations[r] for r in projection.reps_by_item.get(item_id, [])]
    rep = next((r for r in reversed(reps) if r.text.strip()), None)
    if rep is None:
        raise ValueError("This source has no text to read.")
    shown = rep.text[:MAX_MATERIAL]
    answer = log_and_complete(client, repo, purpose="source_criticism", item_ids=(item_id,), task=task, max_tokens=2000,
                              messages=[{"role": "system", "content": _SYSTEM}, {"role": "user", "content": as_material(shown)}])
    suspicious = instruction_warning.get()
    proposals = _parse(answer)
    saved = 0
    for p in proposals[:MAX_PROPOSALS]:
        quote = str(p.get("quote") or "").strip()
        start = shown.find(quote) if quote else -1
        try:
            text, source_class = _checked(repo, item_id, str(p.get("field")), str(p.get("text") or ""), str(p.get("source_class") or ""))
        except ValueError:
            continue
        if start < 0:
            continue
        repo.events.append("criticism.proposed", criticism_id=new_ulid(), item_id=item_id, field=p["field"], text=text, quote=quote,
                           source_class=source_class, evidence=_loc_dict(Locator(item_id, rep.rep_id, start, start + len(quote))),
                           model=client.config.model, instruction_like=suspicious, actor=actor, task=task)
        saved += 1
    dropped = len(proposals) - saved
    repo.events.append("criticism.checked", item_id=item_id, model=client.config.model, saved=saved, dropped=dropped, actor=actor, task=task)
    return saved, dropped
