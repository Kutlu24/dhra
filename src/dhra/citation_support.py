"""Does the cited passage support the sentence? Three categories, and only a person can make the first.

* "human-approved support": a researcher decided, as an event, that this passage supports this sentence.
* "model suggestion: appears to support": a model proposed it. Never evidence. It stands only if the model quoted the
  passage verbatim and the sentence's content words occur in the passage (so a passage that says the opposite, or
  something else, is not offered as support); otherwise the result is "no support or unclear".
* "no support or unclear".

If no model was asked, the result is "not assessed", which is not "no support".

Only passages that were shown are assessed. The sentence itself is never stored, only its hash, and neither is the
model's quotation, only its hash. Erasing a source removes these events with it (they carry its ids).
"""

from __future__ import annotations

import hashlib
import json
import re

from dhra.citations import verbatim
from dhra.llm import DATA_RULE, ClassificationError, LLMClient, LLMError, as_material, log_and_complete
from dhra import relations
from dhra.models import Locator
from dhra.repo import DHRARepo

HUMAN = "human-approved support"
MODEL = "model suggestion: appears to support"
NONE = "no support or unclear"
NOT_ASSESSED = "not assessed"
MAX_PAIRS = 20

_PROMPT = (
    "For each numbered pair, decide whether the PASSAGE supports the SENTENCE. Reply with JSON only: a list of "
    '{"n": 1, "verdict": "supports" | "not_support" | "unclear", "quote": "words copied exactly from the passage"}. '
    "Say supports only if the passage says what the sentence says. If the passage says the opposite or something "
    "else, say not_support. Do not judge which claim is true.")
_WORD = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
_STOP = frozenset("the and was were that this with from for are but not has had have its they their been which into than then also".split())


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _key(sentence: str, locator: Locator) -> tuple:
    return (sha(" ".join(sentence.split())), locator.item_id, locator.rep_id, locator.start, locator.end)


def _loc_dict(l: Locator) -> dict:
    return {"item_id": l.item_id, "rep_id": l.rep_id, "start": l.start, "end": l.end}


def _content_words(text: str) -> set[str]:
    return {w.casefold() for w in _WORD.findall(text)} - _STOP


def _covers(sentence: str, passage: str) -> bool:
    """Every content word of the sentence occurs in the passage (as written, or as the start of a longer word)."""
    have = _content_words(passage)
    return all(any(h == w or h.startswith(w[:5]) and w[:5] == h[:5] for h in have) for w in _content_words(sentence))


def human_decisions(repo: DHRARepo) -> dict[tuple, dict]:
    found: dict[tuple, dict] = {}
    for e in repo.events.read_all():
        if e["type"] == "support.decided":
            l = e["locator"]
            found[(e["sentence_sha256"], l["item_id"], l["rep_id"], l["start"], l["end"])] = e
    return found


def approval_state(repo: DHRARepo, sentence: str, locator: Locator, decisions: dict[tuple, dict] | None = None) -> tuple[str, str]:
    """(state, reason) of a researcher's decision about this sentence and place:
    ("", "") no decision; ("rejected", "") a person said it does not support; ("approved", "") a person said it supports and the
    place is as it was; ("stale", reason) the decision stays in the log but no longer carries: the item is gone or excluded,
    the place no longer resolves, its words differ from the ones decided on, or a later representation of the item
    (a correction, a new reading) was made after it. A stale decision is shown for review again, never passed on."""
    d = (decisions if decisions is not None else human_decisions(repo)).get(_key(sentence, locator))
    return ("", "") if d is None else _state_of(repo, d, locator)


def _state_of(repo: DHRARepo, d: dict, locator: Locator) -> tuple[str, str]:
    if d["decision"] != "supports":
        return "rejected", ""
    problem = relations.place_problem(repo, locator, d.get("passage_sha256", ""))
    if problem:
        return "stale", problem
    if d.get("relation_id"):  # a decision bound to a recorded relation stands only while that very version stands
        now = relations.current(repo).get(d["relation_id"])
        if now is None:
            return "stale", "relation_withdrawn"
        if now.version != d.get("relation_version"):
            return "stale", "relation_changed"
    return "approved", ""


class Refused(ValueError):
    """The server will not record this approval; `verdict` is `relations.judge`'s answer (codes only)."""

    def __init__(self, verdict: dict) -> None:
        super().__init__("This passage cannot be approved for this sentence: " + ", ".join(verdict["reasons"]) + ".")
        self.verdict = verdict


def _target(repo: DHRARepo, occurrence_id: str, target_type: str, speaker: str) -> dict | None:
    if not (occurrence_id or target_type or speaker):
        return None
    if occurrence_id and occurrence_id not in relations.occurrences(repo):
        raise ValueError("That event is not defined in this project.")
    if target_type and target_type not in relations.TARGET_TYPES:
        raise ValueError(f"A sentence is about an event in one of these ways: {', '.join(relations.TARGET_TYPES)}.")
    return {"occurrence_id": occurrence_id, "type": target_type or "occurrence", "speaker": speaker.strip()[:200]}


def decide(repo: DHRARepo, *, sentence: str, locator: Locator, supports: bool, actor: str, note: str = "",
           target_occurrence_id: str = "", target_type: str = "", target_speaker: str = "", relation_id: str = "") -> None:
    """A researcher's decision about one sentence and one passage. The latest decision stands; earlier ones stay in the log.

    When the sentence is about a defined event (a `target`) or the passage has a recorded relation, the decision is checked on
    the server against `relations.judge` and bound to that relation's version and that target: approving a passage that is about
    another event, or whose only relation is a model's proposal, is refused, whatever the client sent. The same decision sent
    twice is one decision."""
    passage = repo.resolve(locator)
    if not actor.strip() or not sentence.strip():
        raise ValueError("A decision needs a sentence and the person who decides.")
    target = _target(repo, target_occurrence_id, target_type, target_speaker)
    found, waiting = relations.at_place(repo, locator)
    if relation_id:
        found = [r for r in found if r.relation_id == relation_id]
        if not found:
            raise ValueError("That relation does not hold for this passage.")
    verdict = relations.judge(place_problem=relations.place_problem(repo, locator), last_decision="supports" if supports else "does_not_support",
                              relations=found, candidates=waiting, target=target)
    key = _key(sentence, locator)
    bound = {"target_occurrence_id": target["occurrence_id"] if target else "", "target_type": target["type"] if target else "",
             "target_speaker": target["speaker"] if target else "", "relation_id": verdict["relation_id"] if target or found else "",
             "relation_version": verdict["relation_version"] if target or found else 0}
    if supports:
        repo.events.append("support.judged", rule_version=verdict["rule_version"], decision=verdict["decision"], reasons=verdict["reasons"],
                           sentence_sha256=key[0], locator=_loc_dict(locator), relation_id=bound["relation_id"], actor=actor)
        if verdict["decision"] != "allow":
            raise Refused(verdict)
    fresh = {"decision": "supports" if supports else "does_not_support", "note": note.strip()[:1000], **bound}
    before = human_decisions(repo).get(key)
    if before is not None and all(before.get(k, "" if k != "relation_version" else 0) == v for k, v in fresh.items()) \
            and before.get("passage_sha256") == sha(passage.text):
        return  # the same decision again is not a second approval
    repo.events.append("support.decided", sentence_sha256=key[0], locator=_loc_dict(locator), passage_sha256=sha(passage.text),
                       actor=actor, **fresh)


def _ask(repo: DHRARepo, client: LLMClient, pairs: list[tuple[str, Locator]], task: str | None) -> dict[int, dict]:
    body = "\n\n".join(f"{n}. SENTENCE: {s}\nPASSAGE: {repo.resolve(l).text}" for n, (s, l) in enumerate(pairs, 1))
    reply = log_and_complete(client, repo, purpose="citation_support", task=task, max_tokens=800,
                             item_ids=tuple(sorted({l.item_id for _s, l in pairs})), messages=[
        {"role": "system", "content": _PROMPT + DATA_RULE}, {"role": "user", "content": as_material(body)}])
    match = re.search(r"\[.*\]", reply, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else []
    except ValueError:
        data = []
    return {d["n"]: d for d in data if isinstance(d, dict) and isinstance(d.get("n"), int) and 1 <= d["n"] <= len(pairs)}


def check_support(repo: DHRARepo, pairs: list[tuple[str, Locator]], *, shown: list[Locator] | None = None,
                  client: LLMClient | None = None, task: str | None = None) -> list[dict]:
    """[{"sentence", "locator", "category", "reason"}] in the order given. Records the model's suggestions as
    `support.proposed` events (hashes only)."""
    if len(pairs) > MAX_PAIRS:
        raise ValueError(f"At most {MAX_PAIRS} sentences can be checked at once.")
    decided = human_decisions(repo)
    shown_keys = None if shown is None else {(l.item_id, l.rep_id, l.start, l.end) for l in shown}
    results: list[dict | None] = [None] * len(pairs)
    to_ask: list[int] = []
    for i, (sentence, locator) in enumerate(pairs):
        base = {"sentence": sentence, "locator": locator}
        if shown_keys is not None and (locator.item_id, locator.rep_id, locator.start, locator.end) not in shown_keys:
            results[i] = {**base, "category": NOT_ASSESSED, "reason": "this passage was not shown, so nothing is assessed"}
        elif (d := decided.get(_key(sentence, locator))) is not None:
            state, why = approval_state(repo, sentence, locator, decided)
            ok = state == "approved"
            if state == "stale":  # the earlier decision stays in the log; this use needs a new look
                results[i] = {**base, "category": NOT_ASSESSED, "reason": f"an earlier decision by {d['actor']} no longer applies ({why}); look again"}
            else:
                results[i] = {**base, "category": HUMAN if ok else NONE,
                              "reason": f"decided by {d['actor']}" + ("" if ok else ": does not support")}
        else:
            to_ask.append(i)
    answers: dict[int, dict] = {}
    if to_ask and client is not None:
        try:
            answers = _ask(repo, client, [pairs[i] for i in to_ask], task)
        except ClassificationError:
            raise  # a refusal because of classification is shown, not turned into "not assessed"
        except LLMError:
            answers = {}
    for n, i in enumerate(to_ask, 1):
        sentence, locator = pairs[i]
        base = {"sentence": sentence, "locator": locator}
        if client is None:
            results[i] = {**base, "category": NOT_ASSESSED, "reason": "no model was asked; this is not 'no support'"}
            continue
        answer = answers.get(n)
        passage = repo.resolve(locator).text
        if not answer:
            results[i] = {**base, "category": NOT_ASSESSED, "reason": "the model gave no usable answer for this sentence"}
        elif answer.get("verdict") == "supports" and isinstance(answer.get("quote"), str) and verbatim(answer["quote"], [passage]) \
                and answer["quote"].strip() and _covers(sentence, passage):
            results[i] = {**base, "category": MODEL, "reason": "a suggestion only; a person has not confirmed it"}
            repo.events.append("support.proposed", sentence_sha256=_key(sentence, locator)[0], locator=_loc_dict(locator),
                               quote_sha256=sha(answer["quote"]), actor="model", task=task)
        else:
            results[i] = {**base, "category": NONE, "reason": "the model did not show support that holds against the passage"}
    return results


def support_export(repo: DHRARepo) -> dict:
    """What may be passed on and what was held back, by the same rule (`relations.judge`) applied now. A decision whose item
    was erased, excluded or superseded, whose relation changed or was withdrawn, or whose passage is about another event than
    the sentence stays in the log and is listed as held back with reason codes: never passed on."""
    from dhra import source_roles

    decisions = human_decisions(repo)
    recorded = source_roles.roles(repo)
    occ = relations.occurrences(repo)
    out: dict = {"rule_version": relations.RULE_VERSION, "allowed": [], "held_back": []}
    for k, e in sorted(decisions.items()):
        if e["decision"] != "supports":
            continue
        l = e["locator"]
        loc = Locator(l["item_id"], l["rep_id"], l["start"], l["end"])
        found, waiting = relations.at_place(repo, loc)
        target = None
        if e.get("target_occurrence_id") or e.get("target_type"):
            target = {"occurrence_id": e.get("target_occurrence_id", ""), "type": e.get("target_type") or "occurrence",
                      "speaker": e.get("target_speaker", "")}
        bound = {"relation_id": e.get("relation_id", ""), "relation_version": e.get("relation_version", 0),
                 "occurrence_id": e.get("target_occurrence_id", ""), "type": e.get("target_type", "")} if e.get("relation_id") else None
        verdict = relations.judge(place_problem=relations.place_problem(repo, loc, e.get("passage_sha256", "")), last_decision="supports",
                                  relations=found, candidates=waiting, target=target, bound=bound)
        if verdict["decision"] == "allow":
            role = recorded.get(l["item_id"])  # passed on with the decision, so a reader sees what kind of source it rests on
            entry = {"sentence_sha256": k[0], "locator": l, "decided_by": e["actor"], "source_role": role.role if role else ""}
            if verdict["relation_id"]:
                r = next(r for r in found if r.relation_id == verdict["relation_id"])
                entry["relation"] = {"relation_id": r.relation_id, "version": r.version, "type": r.type, "speaker": r.speaker,
                                     "publication": r.publication, "event": occ[r.occurrence_id].label if r.occurrence_id in occ else "",
                                     "event_id": r.occurrence_id, "proposition": r.proposition, "certainty": r.certainty}
            out["allowed"].append(entry)
        else:
            out["held_back"].append({"sentence_sha256": k[0], "locator": l, "reasons": verdict["reasons"], "next_step": verdict["next_step"],
                                     "problem_relation": verdict["problem_relation"]})
    return out


def exportable_support(repo: DHRARepo) -> list[dict]:
    """What may be passed on as supported: human decisions only, the latest per sentence and passage, and only those still in
    force and that the relation rule allows (`support_export`)."""
    return support_export(repo)["allowed"]
