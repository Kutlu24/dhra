"""Chat -- a conversational front end over the same evidence-first
discipline as everything else in this repo. Not a general-purpose
chatbot: every answer is grounded in a real `evidence.search()` call,
and there is no answer at all when there's no evidence, same rule
`response.py` already enforces structurally (I10) applied here too.

Deliberately stateless on the server: a public demo deployment can have
multiple concurrent strangers using it, and there is no account system
(OPEN_QUESTIONS.md #21) to keep their conversations apart. Conversation
history round-trips through the caller (the web UI's hidden form field)
instead of living in server memory -- nobody's chat leaks into anyone
else's.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dhra import admission, claim_answers, hybrid, signals
from dhra.citations import check_answer, cited_statements
from dhra.llm import DATA_RULE, LLMClient, LLMError, as_material, log_and_complete
from dhra.evidence import search as evidence_search
from dhra.models import Passage
from dhra.repo import DHRARepo
from dhra.rerank import RerankConfig, Reranker
from dhra.semantic import EmbedConfig, Embedder

_CHAT_SYSTEM_PROMPT = (
    "You are answering a historian's question using ONLY the evidence excerpts given below, "
    "drawn from their own primary-source corpus. Cite the locator (in square brackets) for "
    "every claim you make. If the excerpts do not support an answer, say plainly that you "
    "don't know and do not guess -- never state anything as fact that is not directly "
    "supported by the excerpts you were given."
)

# Web UI language (dhra.web.i18n), never the evidence's own language --
# the excerpts above stay exactly as ingested either way; this only
# steers which language the model answers IN.
_RESPONSE_LANGUAGE_NAMES = {"en": "English", "de": "German", "fr": "French", "it": "Italian"}


NO_PASSAGE_NOTE = (
    "No passage of the corpus shares words with this question, so there is nothing to answer from. "
    "This is not evidence of non-occurrence."
)


def _retrieval_tools() -> tuple[Embedder | None, Reranker | None]:
    """Search by meaning and the reranker, as the operator configures them (DHRA_EMBED_*, DHRA_RERANK_*). Whatever is not
    configured simply does not take part: the word search always does."""
    embed, rerank = EmbedConfig.from_env(), RerankConfig.from_env()
    return (Embedder(embed) if embed else None), (Reranker(rerank) if rerank else None)


def answer_style(environ: dict[str, str] | None = None) -> str:
    """"claims" (default): the model answers as a list of claims, each with a quotation that code looks up. "prose": running text.
    The operator sets DHRA_CHAT_STYLE."""
    chosen = ((os.environ if environ is None else environ).get("DHRA_CHAT_STYLE") or "claims").strip().lower()
    return "prose" if chosen == "prose" else "claims"


def check_turn(repo: DHRARepo, text: str, structured: dict | None, passages: list[Passage], *, question: str = "", lang: str = "en") -> dict:
    """Every deterministic check on one model answer, from the answer and the passages it was shown. The page calls it again for
    each earlier turn, so an answer keeps its warnings for as long as it is on the screen."""
    shown = [p.locator for p in passages]
    if structured is not None:
        check = claim_answers.check(repo, structured, passages, question=question, lang=lang)
        text = claim_answers.as_text({**structured, "not_answered": ""})
    else:
        check = check_answer(repo, text, shown, passages=passages, question=question)
        by_place = {claim_answers.place(p): p.text for p in passages}
        check["look"] = []
        for sentence, places in cited_statements(text):
            own = [by_place[p] for p in places if p in by_place]
            if own and (found := signals.differences(sentence, own, question=question, lang=lang)):
                check["look"].append({"sentence": sentence, "look": found})
    check["role_limited"] = admission.role_limited(repo, text, shown)
    check["relation_flagged"] = admission.relation_flagged(repo, text, shown)
    check["decision"] = admission.answer_decision(check)
    return check


def is_strict(profile_id: str, environ: dict[str, str] | None = None) -> bool:
    """Whether answers of this model are held back behind a warning when the check finds a quotation that is in no
    excerpt, or a citation that matches none. DHRA_CHAT_STRICT_PROFILES: comma-separated profile ids, or "*" for all."""
    env = os.environ if environ is None else environ
    listed = [x.strip() for x in (env.get("DHRA_CHAT_STRICT_PROFILES") or "").split(",") if x.strip()]
    return bool(profile_id) and ("*" in listed or profile_id in listed)


@dataclass(frozen=True)
class ChatTurnResult:
    evidence: tuple[Passage, ...]
    absence_note: str | None
    answer: str | None  # None when there was no evidence to answer from, or the LLM call itself failed
    llm_error: str | None = None  # set only when a call was attempted and the backend failed (rate limit, bad key, timeout, ...)
    structured: dict | None = None  # the answer as claims with quotations (`dhra.claim_answers`), when it was given that way
    check: dict | None = None  # dhra.citations.check_answer of `answer`, with the admission decision under "decision"
    search_error: str | None = None  # the search itself failed (an error class name, never text of a source)
    state: str = ""  # dhra.admission.turn_state: draft, not_run, no_results, search_error or model_error


def _items_of(history: list[dict]) -> set[str]:
    """The sources earlier answers rest on. Those answers are sent again with the conversation, in the model's own words, so
    their sources count when it is decided whether the material may go to this model."""
    return {p["locator"]["item_id"] for h in history for p in h.get("evidence") or [] if isinstance(p, dict) and p.get("locator")}


def answer(
    repo: DHRARepo,
    client: LLMClient | None,
    *,
    question: str,
    history: list[dict],
    max_passages: int = 8,
    lang: str = "en",
    task: str | None = None,
    retrieval: str = "hybrid",
    style: str = "prose",
    temperature: float | None = None,
) -> ChatTurnResult:
    """`history`: prior turns as [{"role": "user"|"assistant", "text": ...}, ...] --
    supplied by the caller each time (see module docstring), not stored here.
    `client=None` returns evidence only, no generated answer -- same
    graceful "not configured" degradation as the rest of the web UI.
    `lang`: the web UI's selected language (dhra.web.i18n) -- steers which
    language the model answers in, nothing about how evidence is searched
    or what it says.
    `retrieval`: "hybrid" (default) finds passages by words and, where configured, by meaning with a reranker -- a
    question in ordinary words finds its passage. "literal" is the old exact-phrase search, which finds nothing for a
    question asked in a sentence. `style`: see `answer_style`. `temperature`: for evaluation runs; None is the default (0.0). Either way the model is only shown passages of the corpus, each bound to its locator."""
    if retrieval == "literal":
        response = evidence_search(repo, question, task=task)
        found, absence = response.evidence, response.absence_note
    else:
        try:
            embedder, reranker = _retrieval_tools()
            found = tuple(hybrid.search(repo, question, embedder=embedder, reranker=reranker, limit=max_passages).passages)
        except (OSError, ValueError) as exc:  # a failed search is not "found nothing"
            return ChatTurnResult(evidence=(), absence_note=None, answer=None, search_error=type(exc).__name__,
                                  state=admission.turn_state(found=0, asked=False, absence_note=None, llm_error=None, search_error=type(exc).__name__))
        absence = None if found else NO_PASSAGE_NOTE
    if not found:
        return ChatTurnResult(evidence=(), absence_note=absence, answer=None, state=admission.NO_RESULTS)

    if client is None:
        return ChatTurnResult(evidence=found, absence_note=None, answer=None, state=admission.NOT_RUN)

    shown = list(found[:max_passages])
    language_name = _RESPONSE_LANGUAGE_NAMES.get(lang, "English")
    if style == "claims":
        excerpts = claim_answers.numbered(shown)
        system_prompt = f"{claim_answers.PROMPT}{DATA_RULE} Write the claims and not_answered in {language_name}, regardless of the language of the evidence excerpts; quotes stay in the language of the excerpt."
    else:
        excerpts = "\n".join(
            f"- [{p.locator.item_id}/{p.locator.rep_id}:{p.locator.start}-{p.locator.end}] \"{p.text}\""
            for p in shown
        )
        system_prompt = f"{_CHAT_SYSTEM_PROMPT}{DATA_RULE} Answer in {language_name}, regardless of the language of the evidence excerpts."
    history_messages = [{"role": h["role"], "content": h["text"]} for h in history if h.get("role") in ("user", "assistant") and h.get("text")]
    messages = (
        [{"role": "system", "content": system_prompt}]
        + history_messages
        + [{"role": "user", "content": f"Evidence:\n{as_material(excerpts)}\n\nQuestion: {question}"}]
    )
    try:
        answer_text = log_and_complete(client, repo, purpose="chat_answer", messages=messages, task=task,
                                       item_ids=tuple(sorted({p.locator.item_id for p in shown} | _items_of(history))),
                                       **({"max_tokens": 2048} if style == "claims" else {}),
                                       **({"temperature": temperature} if temperature is not None else {}))
    except LLMError as exc:
        return ChatTurnResult(evidence=found, absence_note=None, answer=None, llm_error=str(exc), state=admission.MODEL_ERROR)
    structured = None
    if style == "claims":
        structured = claim_answers.parse(answer_text, shown)
        answer_text = claim_answers.as_text(structured) if structured else claim_answers.with_places(answer_text, shown)
    check = check_turn(repo, answer_text, structured, shown, question=question, lang=lang)
    repo.events.append("proposal.checked", purpose="chat_citation", profile=client.config.profile or client.config.model,
                       proposed=len(check["cited"]) + len(check["unknown"]), rejected=len(check["unknown"]),
                       unverified_quotes=len(check["unverified_quotes"]), task=task,
                       rule_version=check["decision"]["rule_version"], reasons=check["decision"]["reasons"],
                       no_valid_citation=check["no_valid_citation"])
    return ChatTurnResult(evidence=found, absence_note=None, answer=answer_text, structured=structured, check=check, state=admission.DRAFT)
