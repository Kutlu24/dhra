"""Query proposals (Master 35). The model proposes search wording; the
researcher picks; the ordinary deterministic search runs it. Nothing the model
writes ever appears as a publication."""

from __future__ import annotations

import json
import re

from dhra.discovery.model import clean_text
from dhra.llm import DATA_RULE, LLMClient, as_material, log_and_complete
from dhra.repo import DHRARepo

MAX_PROPOSALS = 12
KINDS = ("synonym", "translation", "historical_spelling", "related_concept", "author", "counter_position")

_PROMPT = (
    "You help a historian search bibliographic catalogues. For the research question given, propose short "
    "search queries: synonyms, English, German and French wording, historical spelling variants, related "
    "concepts, relevant authors' names only if the question names them, and queries that would find the "
    "opposing position. Do not cite or name any publication. Reply with a JSON list only: "
    f'[{{"query": "...", "kind": one of {list(KINDS)}, "why": "..."}}], at most {MAX_PROPOSALS} entries.'
)


class PlannerError(Exception):
    pass


def propose_queries(repo: DHRARepo, client: LLMClient, question: str, *, task: str | None = None) -> list[dict]:
    question = " ".join(question.split())
    if not question or len(question) > 500:
        raise PlannerError("A question of at most 500 characters is needed.")
    reply = log_and_complete(client, repo, purpose="query_planning", task=task, messages=[
        {"role": "system", "content": _PROMPT + DATA_RULE}, {"role": "user", "content": as_material(question)}])
    match = re.search(r"\[.*\]", reply, re.DOTALL)
    try:
        items = json.loads(match.group(0)) if match else None
    except ValueError:
        items = None
    if not isinstance(items, list):
        raise PlannerError("The model did not return a list of queries.")
    proposals: dict[str, dict] = {}
    for item in items:
        if isinstance(item, dict) and (query := clean_text(item.get("query"))[:200]):
            kind = item.get("kind") if item.get("kind") in KINDS else "related_concept"
            proposals.setdefault(query.casefold(), {"query": query, "kind": kind, "why": clean_text(item.get("why"))[:300]})
    return list(proposals.values())[:MAX_PROPOSALS]
