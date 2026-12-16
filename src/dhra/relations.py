"""Who said what about which event, and which passage shows it.

A model sentence can sit on a valid place and still be about the wrong thing: a passage on the 1897 embassy statement
cited for the 1876 alliance denial, a fear reported by a newspaper turned into a fact, a local border incident taken for
a judgement on the whole war. A valid place does not say that. This module records, per passage, what a *person* says it
is: the speaker, the publication, the event it is about (an event the project has defined), its date, the proposition
it states or rejects, how sure the source is, and what kind of relation it is (direct support, a denial, a concern, a
retrospective account, context). A model may propose such a record; a proposal counts for nothing until a researcher
records it.

`judge` is a pure function of fixed inputs the server prepares: the same inputs give the same decision and the same reason
order. It does not read the words of the passage and it does not know history; it compares what people recorded. It
never uses a similarity score, a second model or model agreement. Where nothing was recorded (no relation, no target) the
older behaviour stays: the place and the researcher's decision are all that is asked.

Events in the log: `occurrence.defined`, `relation.recorded` (versioned), `relation.proposed` (a model's candidate),
`relation.withdrawn`. The proposition and the speaker are kept as the researcher wrote them: they are the researcher's
words about a source, not source text.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from dhra.llm import DATA_RULE, LLMClient, LLMError, as_material, log_and_complete
from dhra.models import Locator
from dhra.repo import DHRARepo

RULE_VERSION = "relations-1"

TYPES = ("direct_support", "denial", "concern", "retrospective", "context")
CERTAINTY = ("certain", "probable", "possible", "fear_or_rumour")
SPEECH_ACTS = ("assertion", "denial", "report", "fear", "accusation", "defence", "other")
# what a sentence says about an event -> which recorded relations may stand under it as direct support
TARGET_TYPES = ("occurrence", "denial", "concern", "context")
COMPATIBLE = {
    "occurrence": ("direct_support", "retrospective"),  # a retrospective account of the same event still shows that it happened
    "denial": ("denial", "retrospective"),
    "concern": ("concern",),
    "context": ("context", "retrospective", "concern"),
}
_DATE = re.compile(r"^\d{4}(-\d{2}(-\d{2})?)?$")
MAX_TEXT = 1000


@dataclass(frozen=True)
class Occurrence:
    occurrence_id: str
    label: str
    date_from: str
    date_to: str
    place_label: str
    actor: str


@dataclass(frozen=True)
class Relation:
    relation_id: str
    version: int
    locator: Locator
    passage_sha256: str
    speaker: str
    publication: str
    occurrence_id: str
    report_date: str
    speech_act: str
    proposition: str
    certainty: str
    type: str
    source: str  # "researcher" (counts) or "model" (a proposal; counts for nothing)
    actor: str
    quote: str = ""
    model: str = ""


def _date(value: str, what: str) -> str:
    value = (value or "").strip()
    if value and not _DATE.match(value):
        raise ValueError(f"{what} is a year, a month (YYYY-MM) or a day (YYYY-MM-DD), or empty when unknown.")
    return value


def define_occurrence(repo: DHRARepo, *, label: str, date_from: str = "", date_to: str = "", place_label: str = "", actor: str) -> str:
    """An event the project works with. Only a person defines one; the place is a label, not an identity."""
    from dhra.ulid import new_ulid

    if not label.strip() or not actor.strip():
        raise ValueError("An event needs a name and the person who defines it.")
    oid = new_ulid()
    repo.events.append("occurrence.defined", occurrence_id=oid, label=label.strip()[:200], date_from=_date(date_from, "The start date"),
                       date_to=_date(date_to, "The end date"), place_label=place_label.strip()[:200], actor=actor)
    return oid


def occurrences(repo: DHRARepo) -> dict[str, Occurrence]:
    return {e["occurrence_id"]: Occurrence(e["occurrence_id"], e["label"], e.get("date_from", ""), e.get("date_to", ""),
                                           e.get("place_label", ""), e.get("actor", ""))
            for e in repo.events.read_all() if e["type"] == "occurrence.defined"}


def _loc(d: dict) -> Locator:
    return Locator(d["item_id"], d["rep_id"], d["start"], d["end"])


def _ld(l: Locator) -> dict:
    return {"item_id": l.item_id, "rep_id": l.rep_id, "start": l.start, "end": l.end}


def _clean(value: str, size: int = MAX_TEXT) -> str:
    return " ".join((value or "").split())[:size]


def _fields(*, speaker, publication, occurrence_id, report_date, speech_act, proposition, certainty, type, occurrences_known) -> dict:
    if type not in TYPES:
        raise ValueError(f"A relation is one of: {', '.join(TYPES)}.")
    if certainty and certainty not in CERTAINTY:
        raise ValueError(f"Certainty is one of: {', '.join(CERTAINTY)}, or empty when unknown.")
    if speech_act and speech_act not in SPEECH_ACTS:
        raise ValueError(f"A speech act is one of: {', '.join(SPEECH_ACTS)}, or empty when unknown.")
    if occurrence_id and occurrence_id not in occurrences_known:
        raise ValueError("That event is not defined in this project. Define it first; an event is never made up on the way.")
    return {"speaker": _clean(speaker, 200), "publication": _clean(publication, 200), "occurrence_id": occurrence_id,
            "report_date": _date(report_date, "The report date"), "speech_act": speech_act, "proposition": _clean(proposition),
            "certainty": certainty, "relation_type": type}


def _passage_sha(repo: DHRARepo, locator: Locator) -> str:
    from dhra.citation_support import sha

    return sha(repo.resolve(locator).text)  # raises ValueError when the place does not resolve


def record_relation(repo: DHRARepo, *, locator: Locator, actor: str, relation_id: str = "", speaker: str = "", publication: str = "",
                    occurrence_id: str = "", report_date: str = "", speech_act: str = "", proposition: str = "",
                    certainty: str = "", type: str) -> str:
    """A researcher's record. With an existing `relation_id` it makes the next version; the earlier one stays in the log."""
    from dhra.ulid import new_ulid

    if not actor.strip():
        raise ValueError("A relation needs the person who records it.")
    fields = _fields(speaker=speaker, publication=publication, occurrence_id=occurrence_id, report_date=report_date,
                     speech_act=speech_act, proposition=proposition, certainty=certainty, type=type, occurrences_known=occurrences(repo))
    sha_ = _passage_sha(repo, locator)
    previous = [r for r in all_recorded(repo) if r.relation_id == relation_id] if relation_id else []
    if relation_id and not previous:
        raise ValueError("No relation has that id.")
    rid = relation_id or new_ulid()
    repo.events.append("relation.recorded", relation_id=rid, version=(previous[-1].version + 1) if previous else 1,
                       locator=_ld(locator), passage_sha256=sha_, source="researcher", actor=actor, **fields)
    return rid


def withdraw_relation(repo: DHRARepo, *, relation_id: str, actor: str) -> None:
    if not any(r.relation_id == relation_id for r in all_recorded(repo)) and relation_id not in {p.relation_id for p in proposals(repo)}:
        raise ValueError("No relation has that id.")
    repo.events.append("relation.withdrawn", relation_id=relation_id, actor=actor)


def _from_event(e: dict) -> Relation:
    return Relation(e["relation_id"], e.get("version", 0), _loc(e["locator"]), e["passage_sha256"], e.get("speaker", ""),
                    e.get("publication", ""), e.get("occurrence_id", ""), e.get("report_date", ""), e.get("speech_act", ""),
                    e.get("proposition", ""), e.get("certainty", ""), e["relation_type"], e["source"], e.get("actor", ""),
                    e.get("quote", ""), e.get("model", ""))


def all_recorded(repo: DHRARepo) -> list[Relation]:
    """Every version of every researcher record, in the order they were made (withdrawn ones included)."""
    return [_from_event(e) for e in repo.events.read_all() if e["type"] == "relation.recorded"]


def _withdrawn(repo: DHRARepo) -> set[str]:
    return {e["relation_id"] for e in repo.events.read_all() if e["type"] == "relation.withdrawn"}


def current(repo: DHRARepo) -> dict[str, Relation]:
    """{relation_id: its latest version} for researcher records that were not withdrawn."""
    gone = _withdrawn(repo)
    latest: dict[str, Relation] = {}
    for r in all_recorded(repo):
        latest[r.relation_id] = r
    return {k: v for k, v in sorted(latest.items()) if k not in gone}


def proposals(repo: DHRARepo) -> list[Relation]:
    """A model's candidates that nobody recorded or withdrew. They count for nothing."""
    gone = _withdrawn(repo) | {r.relation_id for r in all_recorded(repo)}
    return [_from_event(e) for e in repo.events.read_all() if e["type"] == "relation.proposed" and e["relation_id"] not in gone]


def place_problem(repo: DHRARepo, locator: Locator, passage_sha256: str = "") -> str:
    """"" when the place is as it was; otherwise why it no longer carries (a reason code)."""
    from dhra.citation_support import sha

    projection = repo.projection()
    if locator.item_id not in projection.items:
        return "item_unavailable"
    if locator.item_id in projection.active_exclusions:
        return "item_excluded"
    try:
        text = repo.resolve(locator).text
    except (ValueError, KeyError):
        return "place_unresolvable"
    if passage_sha256 and sha(text) != passage_sha256:
        return "passage_changed"
    for rep_id in projection.reps_by_item.get(locator.item_id, []):
        if rep_id == locator.rep_id:
            continue
        try:
            if any(r.rep_id == locator.rep_id for r in projection.representation_chain(rep_id)[1:]):
                return "representation_superseded"
        except ValueError:
            return "place_unresolvable"
    return ""


def _overlaps(a: Locator, b: Locator) -> bool:
    return (a.item_id, a.rep_id) == (b.item_id, b.rep_id) and a.start < b.end and b.start < a.end


def at_place(repo: DHRARepo, locator: Locator) -> tuple[list[Relation], int]:
    """(researcher records that still hold for this place, number of model proposals waiting). A record whose passage changed
    since is not returned: it describes words that are no longer there."""
    fresh = [r for r in current(repo).values() if _overlaps(r.locator, locator) and not place_problem(repo, r.locator, r.passage_sha256)]
    return fresh, sum(1 for p in proposals(repo) if _overlaps(p.locator, locator))


def judge(*, place_problem: str = "", last_decision: str = "", relations: list[Relation] | tuple = (), candidates: int = 0,
          target: dict | None = None, bound: dict | None = None) -> dict:
    """Whether this sentence may pass on this passage as evidence. Pure: fixed inputs in, the same answer out.

    `last_decision`: "", "supports" or "does_not_support" (the researcher's latest, for this sentence and place).
    `target`: what the sentence is about, as a researcher set it: {"occurrence_id", "type", "speaker" (optional)} or None.
    `bound`: what the decision was bound to when it was made: {"relation_id", "relation_version", "occurrence_id", "type"}.
    Blocks come before reviews; reasons are ordered, blocks first."""
    blocks: list[str] = []
    reviews: list[str] = []
    problem: str | None = None
    next_step = ""
    relation_check = "not_required"
    relations = sorted(relations, key=lambda r: (r.relation_id, r.version))

    if place_problem:
        blocks.append(place_problem)
        next_step = "choose_a_valid_source"
    if last_decision == "does_not_support":
        blocks.append("human_rejected")
        next_step = next_step or "choose_a_valid_source"

    chosen: Relation | None = None
    if target or relations or candidates:
        relation_check = "pending"
        pool = list(relations)
        if bound and bound.get("relation_id"):
            pool = [r for r in pool if r.relation_id == bound["relation_id"]] or pool
        elif target and len(pool) > 1:
            same = [r for r in pool if r.occurrence_id == target.get("occurrence_id")]
            pool = same or pool
        if not relations:
            reviews.append("only_model_proposal" if candidates else "no_verified_relation")
            relation_check = "missing"
            next_step = next_step or "record_the_relation"
        elif len(pool) > 1:
            reviews.append("ambiguous_relation")  # two records on one place are never squeezed into one
            relation_check = "ambiguous"
            next_step = next_step or "choose_the_relation"
        else:
            chosen = pool[0]
            if target is None:
                if chosen.type in ("denial", "concern"):
                    reviews.append("target_not_set")  # the absence of a target is never an implicit approval of a denial
                    relation_check = "missing"
                    next_step = next_step or "set_the_target"
                else:
                    relation_check = "ok"
            else:
                if not chosen.occurrence_id:
                    reviews.append("missing_field_event")
                if chosen.type in ("denial", "direct_support") and not chosen.speaker:
                    reviews.append("missing_field_speaker")
                if chosen.type == "denial" and not chosen.proposition:
                    reviews.append("missing_field_proposition")
                if chosen.occurrence_id and target.get("occurrence_id") and chosen.occurrence_id != target["occurrence_id"]:
                    blocks.append("event_mismatch")
                    problem = chosen.relation_id
                if target.get("speaker") and chosen.speaker and target["speaker"].casefold() != chosen.speaker.casefold():
                    blocks.append("speaker_mismatch")
                    problem = chosen.relation_id
                wanted = target.get("type") or "occurrence"
                if chosen.type not in COMPATIBLE.get(wanted, ()):
                    if chosen.type == "denial" and wanted == "occurrence":
                        blocks.append("denial_cannot_support_occurrence")
                    elif chosen.type == "concern" or chosen.certainty == "fear_or_rumour":
                        blocks.append("concern_is_not_event_claim")
                    else:
                        blocks.append("relation_type_mismatch")
                    problem = chosen.relation_id
                elif chosen.certainty == "fear_or_rumour" and wanted in ("occurrence", "denial"):
                    blocks.append("concern_is_not_event_claim")
                    problem = chosen.relation_id
                if blocks and problem:
                    relation_check = "mismatch"
                    next_step = next_step or "correct_the_mapping"
                elif reviews:
                    relation_check = "missing"
                    next_step = next_step or "complete_the_relation"
                else:
                    relation_check = "ok"

    if last_decision == "supports" and chosen is not None and bound is not None and not blocks:
        if bound.get("relation_id") != chosen.relation_id or bound.get("relation_version") != chosen.version:
            reviews.append("approval_stale_relation_changed")
        elif target and (bound.get("occurrence_id") != target.get("occurrence_id") or bound.get("type") != target.get("type")):
            reviews.append("approval_stale_target_changed")
    if last_decision != "supports" and not blocks:
        reviews.append("no_human_decision")
        next_step = next_step or "ask_a_researcher"
    if reviews and not next_step:
        next_step = "review_again"

    decision = "block" if blocks else "review" if reviews else "allow"
    return {"rule_version": RULE_VERSION, "decision": decision, "reasons": [*blocks, *reviews], "problem_relation": problem,
            "next_step": next_step, "position_ok": not place_problem, "relation_check": relation_check,
            "human_decision": last_decision or "none", "evidence_transfer": decision == "allow",
            "relation_id": chosen.relation_id if chosen else "", "relation_version": chosen.version if chosen else 0}


# --- a model may propose; a person decides ---------------------------------------------------------------------------

_PROMPT = (
    "Read the PASSAGE. Reply with JSON only: an object with the keys speaker, publication, event (a short name of the event "
    "it is about), report_date (YYYY, YYYY-MM or YYYY-MM-DD or \"\"), speech_act (assertion, denial, report, fear, accusation, "
    "defence, other), proposition (what is stated or rejected, in a few words), certainty (certain, probable, possible, "
    "fear_or_rumour or \"\"), type (direct_support, denial, concern, retrospective, context) and quote (words copied exactly "
    "from the passage that show it). Leave a value empty when the passage does not say. Do not add what is not written.")


def propose(repo: DHRARepo, client: LLMClient, locator: Locator, *, actor: str, task: str | None = None) -> str:
    """Ask a model for a candidate record. It is stored as a proposal, only if its quotation stands literally in the passage."""
    from dhra.ulid import new_ulid

    text = repo.resolve(locator).text
    reply = log_and_complete(client, repo, purpose="relation_proposal", task=task, max_tokens=500, item_ids=(locator.item_id,), messages=[
        {"role": "system", "content": _PROMPT + DATA_RULE}, {"role": "user", "content": as_material(text[:6000])}])
    match = re.search(r"\{.*\}", reply or "", re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("quote"), str) or data["quote"] not in text or not data["quote"].strip():
        raise LLMError("The model's proposal does not quote the passage literally, so it was not kept.")
    rtype = data.get("type") if data.get("type") in TYPES else "context"
    rid = new_ulid()
    repo.events.append(
        "relation.proposed", relation_id=rid, version=0, locator=_ld(locator), passage_sha256=_passage_sha(repo, locator),
        speaker=_clean(str(data.get("speaker", "")), 200), publication=_clean(str(data.get("publication", "")), 200), occurrence_id="",
        report_date=_date(str(data.get("report_date", "")), "The report date") if _DATE.match(str(data.get("report_date", ""))) or not data.get("report_date") else "",
        speech_act=data.get("speech_act") if data.get("speech_act") in SPEECH_ACTS else "", proposition=_clean(str(data.get("proposition", ""))),
        certainty=data.get("certainty") if data.get("certainty") in CERTAINTY else "", relation_type=rtype, source="model",
        quote=data["quote"][:500], model=client.config.profile or client.config.model, actor=actor)
    return rid
