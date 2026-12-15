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


def decide(repo: DHRARepo, *, sentence: str, locator: Locator, supports: bool, actor: str, note: str = "") -> None:
    """A researcher's decision about one sentence and one passage. The latest decision stands; earlier ones stay in the log."""
    passage = repo.resolve(locator)
    if not actor.strip() or not sentence.strip():
        raise ValueError("A decision needs a sentence and the person who decides.")
    repo.events.append("support.decided", sentence_sha256=_key(sentence, locator)[0], locator=_loc_dict(locator),
                       passage_sha256=sha(passage.text), decision="supports" if supports else "does_not_support",
                       actor=actor, note=note.strip()[:1000])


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
            ok = d["decision"] == "supports"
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


def exportable_support(repo: DHRARepo) -> list[dict]:
    """What may be passed on as supported: human decisions only, the latest per sentence and passage."""
    return [{"sentence_sha256": k[0], "locator": e["locator"], "decided_by": e["actor"]}
            for k, e in sorted(human_decisions(repo).items()) if e["decision"] == "supports"]
