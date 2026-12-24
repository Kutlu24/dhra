"""A second reading by a model, to order a person's work: which claims to check first.

A model reads each claim beside its passage and says what the passage does not say. It can only raise a hand. There is no
answer it can give that makes a claim supported, better or safe, and "nothing noted" is shown as exactly that: models
overlook errors, and a model that wrote the claims overlooks its own most easily. So the page names the model that looked
and says when it is the one that answered. Nothing here writes a support decision; only a person does
(`dhra.citation_support.decide`).
"""

from __future__ import annotations

import json
import re

from dhra.llm import DATA_RULE, LLMClient, as_material, log_and_complete
from dhra.models import Locator
from dhra.repo import DHRARepo

LOOK_FIRST = "look_first"
NOTHING_NOTED = "nothing_noted"
NOT_READ = "not_read"      # the model gave no usable answer for this claim
PROBLEMS = ("number", "person_or_place", "opposite", "not_said", "too_strong", "other_event")
MAX_PAIRS = 20

_PROMPT = (
    "You check citations and look for faults. For each numbered pair, compare the CLAIM with the PASSAGE and nothing else. The "
    "claim may be in another language than the passage. Ask: does the passage itself say all of this? Reply with JSON only, "
    'one entry for every pair: [{"n": 1, "problem": "none", "why": ""}]. problem is one of: none; number (a number, amount or date '
    "differs or is missing); person_or_place (someone or somewhere else); opposite (the passage denies it or says the reverse); "
    "not_said (the passage does not say it); too_strong (the passage says it with doubt, as hearsay, or of a part only); "
    "other_event (the passage is about something else). why: at most 20 words. When in doubt, name the problem. Do not judge "
    "whether the claim is true.")


def look(repo: DHRARepo, client: LLMClient, pairs: list[tuple[str, Locator]], *, task: str | None = None) -> list[dict]:
    """[{"state", "problem", "why"}] in the order given. Raises LLMError (also when the material may not be sent there)."""
    if not pairs:
        return []
    if len(pairs) > MAX_PAIRS:
        raise ValueError(f"At most {MAX_PAIRS} claims can be read at once.")
    body = "\n\n".join(f"{n}. CLAIM: {' '.join(s.split())}\nPASSAGE: {repo.resolve(l).text}" for n, (s, l) in enumerate(pairs, 1))
    reply = log_and_complete(client, repo, purpose="second_look", task=task, max_tokens=300 + 80 * len(pairs),
                             item_ids=tuple(sorted({l.item_id for _s, l in pairs})),
                             messages=[{"role": "system", "content": _PROMPT + DATA_RULE}, {"role": "user", "content": as_material(body)}])
    match = re.search(r"\[.*\]", reply or "", re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else []
    except ValueError:
        data = []
    said = {d["n"]: d for d in data if isinstance(d, dict) and type(d.get("n")) is int}
    out = []
    for n in range(1, len(pairs) + 1):
        problem = said.get(n, {}).get("problem")
        if problem in PROBLEMS:
            why = said[n].get("why")
            out.append({"state": LOOK_FIRST, "problem": problem, "why": " ".join(why.split())[:300] if isinstance(why, str) else ""})
        else:  # an answer outside the list is no answer, never "nothing noted"
            out.append({"state": NOTHING_NOTED if problem == "none" else NOT_READ, "problem": "", "why": ""})
    repo.events.append("proposal.checked", purpose="second_look", profile=client.config.profile or client.config.model, proposed=len(pairs),
                       rejected=0, look_first=sum(o["state"] == LOOK_FIRST for o in out), not_read=sum(o["state"] == NOT_READ for o in out), task=task)
    return out
