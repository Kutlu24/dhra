"""A bounded research run (Master section 6): one fixed sequence, not a model
choosing tools.

  plan  -> the researcher reads and edits it, then approves (checkpoint)
  run   -> retrieve, look for counter-evidence, describe the sources,
           optionally ask library catalogues, optionally write a summary
  audit -> what was done, what is missing, which sentences cite nothing

The model, where one is used, only proposes search wording and writes a
summary over passages that deterministic search found. It starts nothing,
reaches nothing and assigns no epistemic status. The result is a draft for the
researcher to approve or reject. Every step is in the event log.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass

from dhra import source_criticism
from dhra.citations import check_answer
from dhra.drafting import create_draft
from dhra.evidence import search as evidence_search
from dhra.llm import DATA_RULE, LLMClient, LLMError, as_material, estimated_tokens, log_and_complete
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.ulid import new_ulid

log = logging.getLogger(__name__)

MAX_QUERIES = 12  # of each kind
PASSAGES_PER_QUERY = 5
MAX_PASSAGES = 30  # shown to the model
CONTEXT = 200  # characters around a hit, so a passage can be understood
SUMMARY_TOKENS = 1500

_PLAN_PROMPT = (
    "A historian states a research objective about their own primary-source corpus. Propose short literal search "
    "phrases (one to four words, wording likely to appear verbatim in sources): some that would find support, and "
    "some that would find contradicting or complicating material. Reply with JSON only: "
    '{"queries": ["..."], "counter_queries": ["..."]}'
)
_SUMMARY_PROMPT = (
    "You summarise, for a historian, passages retrieved from their corpus, in relation to a research objective. Use "
    "only these passages. After every sentence that states something, cite the passage it rests on by copying its "
    "reference exactly, in square brackets. Quote only verbatim. Say plainly where the passages disagree and what they "
    "do not show. Do not judge which claim is true."
)


class AgentError(ValueError):
    pass


@dataclass(frozen=True)
class Limits:
    model_calls: int = 2
    tokens: int = 40_000  # estimate, sent and received together
    seconds: int = 600

    def checked(self) -> "Limits":
        if not (0 <= self.model_calls <= 5 and 1_000 <= self.tokens <= 200_000 and 10 <= self.seconds <= 3600):
            raise AgentError("The limits are outside what is allowed (0-5 model calls, 1000-200000 tokens, 10-3600 seconds).")
        return self


class Budget:
    def __init__(self, limits: Limits, clock: Callable[[], float] = time.monotonic):
        self.limits, self.clock, self.started = limits, clock, clock()
        self.calls, self.tokens = 0, 0

    def out_of_time(self) -> bool:
        return self.clock() - self.started > self.limits.seconds

    def ask(self, repo: DHRARepo, client: LLMClient, messages: list[dict], *, purpose: str, max_tokens: int, task: str) -> str:
        sent = sum(estimated_tokens(m["content"]) for m in messages)
        if self.calls >= self.limits.model_calls:
            raise AgentError("the limit of model calls is reached")
        if self.tokens + sent + max_tokens > self.limits.tokens:
            raise AgentError("the token budget would be exceeded")
        self.calls += 1
        self.tokens += sent
        reply = log_and_complete(client, repo, purpose=purpose, messages=messages, task=task, max_tokens=max_tokens)
        self.tokens += estimated_tokens(reply)
        return reply


def _queries(values: object) -> list[str]:
    found = (" ".join(str(v).split())[:120] for v in (values if isinstance(values, list) else []))
    return list(dict.fromkeys(q for q in found if q))[:MAX_QUERIES]


def propose_plan(repo: DHRARepo, client: LLMClient, objective: str) -> tuple[list[str], list[str]]:
    reply = log_and_complete(client, repo, purpose="research_plan", messages=[
        {"role": "system", "content": _PLAN_PROMPT + DATA_RULE}, {"role": "user", "content": as_material(objective)}])
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else None
    except ValueError:
        data = None
    if not isinstance(data, dict) or not _queries(data.get("queries")):
        raise AgentError("The model did not return a usable plan; enter the search phrases yourself.")
    return _queries(data.get("queries")), _queries(data.get("counter_queries"))


def plan(repo: DHRARepo, *, objective: str, queries: list[str], counter_queries: list[str], limits: Limits = Limits(),
         actor: str) -> str:
    objective = " ".join(objective.split())
    queries, counter_queries = _queries(queries), _queries(counter_queries)
    if not objective or len(objective) > 500 or not queries:
        raise AgentError("An objective (at most 500 characters) and at least one search phrase are needed.")
    run_id = new_ulid()
    repo.events.append("run.planned", run_id=run_id, objective=objective, queries=queries, counter_queries=counter_queries,
                       limits=asdict(limits.checked()), actor=actor)
    return run_id


def runs(repo: DHRARepo) -> dict[str, dict]:
    """run_id -> what the log says about it, oldest first."""
    found: dict[str, dict] = {}
    for e in repo.events.read_all():
        kind, run_id = e["type"], e.get("run_id")
        if kind == "run.planned":
            found[run_id] = {"plan": e, "approved": None, "steps": [], "finished": None, "cancel": False}
        elif run_id in found:
            run = found[run_id]
            if kind == "run.approved":
                run.update(approved=e, steps=[], finished=None, cancel=False)
            elif kind == "run.step":
                run["steps"].append(e)
            elif kind == "run.cancel_requested":
                run["cancel"] = True
            elif kind == "run.finished":
                run["finished"] = e
    return found


def approve(repo: DHRARepo, run_id: str, *, use_model: bool, catalogues: list[str], actor: str) -> None:
    """The checkpoint: names what may happen beyond reading the corpus."""
    if run_id not in runs(repo):
        raise AgentError("no such research run")
    repo.events.append("run.approved", run_id=run_id, use_model=use_model, catalogues=catalogues, actor=actor)


def cancel(repo: DHRARepo, run_id: str, *, actor: str) -> None:
    if run_id not in runs(repo):
        raise AgentError("no such research run")
    repo.events.append("run.cancel_requested", run_id=run_id, actor=actor)


def execute(repo: DHRARepo, run_id: str, *, client: LLMClient | None = None, catalogue: Callable[[str, str], list] | None = None,
            still_allowed: Callable[[], bool] = lambda: True, clock: Callable[[], float] = time.monotonic) -> str:
    """Carries out an approved run and returns how it ended: "done",
    "done_with_errors", "cancelled", "timed_out" or "failed". `catalogue` is
    called as (query, task) and only if the approval names catalogues."""
    run = runs(repo).get(run_id)
    if run is None or run["approved"] is None or run["finished"] is not None:
        raise AgentError("this run is not approved and waiting")
    planned, approval = run["plan"], run["approved"]
    actor, task = approval["actor"], f"run-{run_id}"
    budget = Budget(Limits(**planned["limits"]), clock)
    errors: list[str] = []

    def step(name: str, detail: dict, ok: bool = True) -> None:
        repo.events.append("run.step", run_id=run_id, name=name, ok=ok, detail=detail, task=task)

    def finish(state: str, draft_id: str = "") -> str:
        repo.events.append("run.finished", run_id=run_id, state=state, draft_id=draft_id, model_calls=budget.calls,
                           tokens_estimated=budget.tokens, task=task)
        return state

    def stop() -> str:
        if runs(repo)[run_id]["cancel"] or not still_allowed():
            return "cancelled"
        return "timed_out" if budget.out_of_time() else ""

    try:
        passages: dict[tuple, dict] = {}
        empty: list[str] = []
        for role, queries in (("support", planned["queries"]), ("counter", planned["counter_queries"])):
            for query in queries:
                if state := stop():
                    return finish(state)
                response = evidence_search(repo, query, task=task, limit=PASSAGES_PER_QUERY)
                hits = []
                for p in response.evidence[:PASSAGES_PER_QUERY]:
                    text = repo.projection().representations[p.locator.rep_id].text
                    start, end = max(0, p.locator.start - CONTEXT), min(len(text), p.locator.end + CONTEXT)
                    key = (p.locator.item_id, p.locator.rep_id, start, end)
                    passages.setdefault(key, {"role": role, "query": query, "text": text[start:end]})
                    hits.append(f"{key[0]}/{key[1]}:{start}-{end}")
                if not hits:
                    empty.append(query)
                step("retrieve" if role == "support" else "counter_evidence", {"query": query, "found": hits})

        criticism = describe_sources(repo, sorted({k[0] for k in passages}))
        step("source_criticism", {"sources": criticism})

        publications: list[str] = []
        if approval["catalogues"] and catalogue is not None:
            for query in planned["queries"][:3]:
                if state := stop():
                    return finish(state)
                try:
                    records = catalogue(query, task)
                    lines = [f"{r.title} ({r.year or 'n.d.'}){' doi:' + r.doi if r.doi else ''}" for r in records[:5]]
                    publications += lines
                    step("catalogue", {"query": query, "found": lines})
                except Exception as exc:  # noqa: BLE001 - one failing catalogue must not end the run
                    log.warning("catalogue step failed: %s", type(exc).__name__)
                    errors.append(f"catalogue search for {query!r} failed")
                    step("catalogue", {"query": query, "error": type(exc).__name__}, ok=False)

        summary, check, unverified = "", None, []
        shown = list(passages.items())[:MAX_PASSAGES]
        if approval["use_model"] and shown:
            if state := stop():
                return finish(state)
            if client is None:
                errors.append("no model was available")
                step("synthesis", {"error": "no model"}, ok=False)
            else:
                material = "\n\n".join(f"[{i}/{r}:{s}-{e}] {v['text']}" for (i, r, s, e), v in shown)
                messages = [{"role": "system", "content": _SUMMARY_PROMPT + DATA_RULE},
                            {"role": "user", "content": f"Objective:\n{as_material(planned['objective'])}\n\nPassages:\n{as_material(material)}"}]
                try:
                    summary = budget.ask(repo, client, messages, purpose="research_synthesis", max_tokens=SUMMARY_TOKENS, task=task)
                    check = check_answer(repo, summary, [Locator(*k) for k, _v in shown])
                    unverified = unverified_quotes(summary, [v["text"] for _k, v in shown])
                    step("synthesis", {"cited": len(check["cited"]), "unknown": len(check["unknown"]), "uncited": len(check["uncited"])})
                except (AgentError, LLMError) as exc:
                    errors.append(f"no summary: {exc}")
                    step("synthesis", {"error": str(exc)}, ok=False)
        if state := stop():
            return finish(state)

        used = {k[0] for k in passages}
        if used - set(repo.projection().items):  # erased while the run was working: its text must not come back
            return finish("cancelled")
        step("audit", {"passages": len(passages), "sources": len(criticism), "queries_without_result": empty, "errors": errors})
        draft_id = create_draft(repo, kind="research_run", actor=actor, task=task, text=report(
            repo, planned, passages, criticism, publications, summary, check, unverified, empty, errors))
        if used - set(repo.projection().items):
            repo.events.erase(lambda events: {e["seq"] for e in events if e.get("draft_id") == draft_id}, "drafts.erased", actor=actor)
            return finish("cancelled")
        return finish("done_with_errors" if errors else "done", draft_id)
    except Exception:  # noqa: BLE001 - the log must say that the run ended
        log.exception("research run failed")
        return finish("failed")


def describe_sources(repo: DHRARepo, item_ids: list[str]) -> list[dict]:
    """What is recorded about each source, and what is missing. No judgement."""
    projection = repo.projection()
    out = []
    for item_id in item_ids:
        item = projection.items[item_id]
        predicates = {projection.assertions[a].predicate for a in projection.assertions_by_item.get(item_id, [])}
        gaps = [f"no {p} recorded" for p in ("creator", "date", "place") if p not in predicates]
        reps = [projection.representations[r] for r in projection.reps_by_item.get(item_id, [])]
        if reps and not reps[-1].quality.manually_corrected:
            gaps.append("text is machine-made or unchecked")
        if item.acquisition.access_basis == "unknown":
            gaps.append("legal access basis unknown")
        if not source_criticism.of_item(repo, item_id).entries:
            gaps.append("no source criticism recorded")
        out.append({"item_id": item_id, "source_id": item.acquisition.source_id, "gaps": gaps})
    return out


def unverified_quotes(summary: str, passages: list[str]) -> list[str]:
    def flat(text: str) -> str:
        return " ".join(text.split()).casefold()

    haystack = [flat(p) for p in passages]
    quotes = re.findall(r'[“"„«]\s*([^“”"„«»]{8,300}?)\s*[”"“»]', summary)
    return [q for q in quotes if not any(flat(q).strip(" .,;:") in h for h in haystack)]


def report(repo, planned, passages, criticism, publications, summary, check, unverified, empty, errors) -> str:
    lines = [f"Research run: {planned['objective']}", f"(corpus version {repo.corpus_version().manifest_hash[:12]})", ""]
    if summary:
        lines += ["MODEL SUMMARY (a proposal; check every sentence against its passage)", summary.strip(), "", "CHECKS"]
        lines += [f"  cited {c['locator']}: {c['status']}" for c in check["cited"]]
        lines += [f"  cites a passage it was never shown: {u}" for u in check["unknown"]]
        lines += [f"  sentence without citation: {u}" for u in check["uncited"]]
        lines += [f"  quotation not found in the passages: {q}" for q in unverified]
        lines.append("")
    for role, title in (("support", "PASSAGES FOUND"), ("counter", "POSSIBLE COUNTER-EVIDENCE (found by counter phrases; read it)")):
        lines.append(title)
        found = [(k, v) for k, v in passages.items() if v["role"] == role]
        lines += [f"  [{i}/{r}:{s}-{e}] ({v['query']}) {' '.join(v['text'].split())}" for (i, r, s, e), v in found] or ["  none"]
        lines.append("")
    lines.append("SOURCES AND WHAT IS NOT RECORDED ABOUT THEM")
    lines += [f"  {c['item_id']} ({c['source_id']}): {', '.join(c['gaps']) or 'nothing obvious missing'}" for c in criticism] or ["  none"]
    if publications:
        lines += ["", "CATALOGUE RECORDS (not evidence; not read)", *(f"  {p}" for p in publications)]
    lines += ["", "WHAT THIS RUN DID NOT ESTABLISH",
              f"  phrases without any result: {', '.join(empty) or 'none'}",
              "  literal phrases only: other wording, languages and unread sources are not covered",
              "  no claim was assessed and no independence of sources was judged"]
    lines += [f"  error: {e}" for e in errors]
    return "\n".join(lines)
