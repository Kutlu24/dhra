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
from dhra.citations import check_answer, quoted_spans, verbatim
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

    def ask(self, repo: DHRARepo, client: LLMClient, messages: list[dict], *, purpose: str, max_tokens: int, task: str,
            item_ids: tuple[str, ...] = ()) -> str:
        sent = sum(estimated_tokens(m["content"]) for m in messages)
        if self.calls >= self.limits.model_calls:
            raise AgentError("the limit of model calls is reached")
        if self.tokens + sent + max_tokens > self.limits.tokens:
            raise AgentError("the token budget would be exceeded")
        self.calls += 1
        self.tokens += sent
        reply = log_and_complete(client, repo, purpose=purpose, messages=messages, task=task, item_ids=item_ids, max_tokens=max_tokens)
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
        failed: list[str] = []
        scopes: list[dict] = []  # what each search ran against, in order
        for role, queries in (("support", planned["queries"]), ("counter", planned["counter_queries"])):
            for query in queries:
                if state := stop():
                    return finish(state)
                try:
                    response = evidence_search(repo, query, task=task, limit=PASSAGES_PER_QUERY)
                except Exception as exc:  # noqa: BLE001 - a failed query is recorded as failed, never as "nothing found"
                    log.warning("search step failed: %s", type(exc).__name__)
                    failed.append(query)
                    errors.append(f"search for {query!r} failed")
                    step("retrieve" if role == "support" else "counter_evidence",
                         {"query": query, "role": role, "error": type(exc).__name__, "detail_version": 2}, ok=False)
                    continue
                hits, matches = [], []
                for p in response.evidence[:PASSAGES_PER_QUERY]:
                    text = repo.projection().representations[p.locator.rep_id].text
                    start, end = max(0, p.locator.start - CONTEXT), min(len(text), p.locator.end + CONTEXT)
                    key = (p.locator.item_id, p.locator.rep_id, start, end)
                    found = passages.setdefault(key, {"role": role, "query": query, "text": text[start:end], "links": []})
                    link = {"role": role, "query": query, "start": p.locator.start, "end": p.locator.end}
                    if link not in found["links"]:  # one passage, every query that found it, no repeats
                        found["links"].append(link)
                    context = f"{key[0]}/{key[1]}:{start}-{end}"
                    hits.append(context)
                    matches.append({"context": context, "start": p.locator.start, "end": p.locator.end})
                if not hits:
                    empty.append(query)
                scopes.append({"role": role, "query": query, "scope": response.corpus_scope, "seq": response.corpus_seq,
                               "version": response.corpus_version, "count": len(hits), "limited": len(hits) >= PASSAGES_PER_QUERY,
                               "absence": response.absence_note})
                # `found` is the original field; the rest (detail_version 2) is what this search ran against. The
                # absence note is the fixed template (scope, OCR confidence, exclusions), never source text.
                detail = {"query": query, "found": hits, "matches": matches, "detail_version": 2, "role": role,
                          "corpus_version": response.corpus_version, "corpus_seq": response.corpus_seq,
                          "corpus_scope": response.corpus_scope, "limit": PASSAGES_PER_QUERY, "result_count": len(hits),
                          "limited": len(hits) >= PASSAGES_PER_QUERY}
                if response.absence_note:
                    detail["absence"] = response.absence_note
                step("retrieve" if role == "support" else "counter_evidence", detail)

        if {k[0] for k in passages} - set(repo.projection().items):  # erased while searching: nothing of it is used
            return finish("cancelled")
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
        shown, left_out = select_shown(passages, MAX_PASSAGES)
        model_input = {"state": "not sent (model off)" if not approval["use_model"] else "not sent (no passages were found)"}
        changed_scope = len({x["scope"] for x in scopes}) > 1
        if approval["use_model"] and shown and changed_scope:
            # the searches did not run over one body of content: a summary would read them as one
            errors.append("no summary: the content searched changed between queries")
            model_input = {"state": "not sent (the searched content changed between queries)"}
            step("synthesis", {"error": "the searched scope changed between queries; approve a new run"}, ok=False)
        elif approval["use_model"] and shown:
            if state := stop():
                return finish(state)
            if client is None:
                errors.append("no model was available")
                model_input = {"state": "not sent (no model available)"}
                step("synthesis", {"error": "no model"}, ok=False)
            else:
                material = "\n\n".join(f"[{i}/{r}:{s}-{e}] {v['text']}" for (i, r, s, e), v in shown)
                messages = [{"role": "system", "content": _SUMMARY_PROMPT + DATA_RULE},
                            {"role": "user", "content": f"Objective:\n{as_material(planned['objective'])}\n\nPassages:\n{as_material(material)}"}]
                counts = {"shown": len(shown), "left_out": len(left_out)}
                try:
                    summary = budget.ask(repo, client, messages, purpose="research_synthesis", max_tokens=SUMMARY_TOKENS, task=task,
                                         item_ids=tuple(sorted({k[0] for k, _v in shown})))
                    model_input = {"state": "sent", **counts}
                    check = check_answer(repo, summary, [Locator(*k) for k, _v in shown])
                    unverified = unverified_quotes(summary, [v["text"] for _k, v in shown])
                    step("synthesis", {"cited": len(check["cited"]), "unknown": len(check["unknown"]), "uncited": len(check["uncited"]), **counts})
                except (AgentError, LLMError) as exc:
                    # the budget refuses before anything is sent; a failed call was sent
                    model_input = {"state": "sent, the call failed", **counts} if isinstance(exc, LLMError) else {"state": f"not sent ({exc})"}
                    errors.append(f"no summary: {exc}")
                    step("synthesis", {"error": str(exc)}, ok=False)
        if state := stop():
            return finish(state)

        used = {k[0] for k in passages}
        if used - set(repo.projection().items):  # erased while the run was working: its text must not come back
            return finish("cancelled")
        step("audit", {"passages": len(passages), "sources": len(criticism), "queries_without_result": empty, "errors": errors,
                       "queries_failed": failed, "scope_changed": changed_scope})
        draft_id = create_draft(repo, kind="research_run", actor=actor, task=task, text=report(
            repo, planned, passages, criticism, publications, summary, check, unverified, empty, errors, model_input,
            scopes, failed))
        if used - set(repo.projection().items):
            repo.events.erase(lambda events: {e["seq"] for e in events if e.get("draft_id") == draft_id}, "drafts.erased", actor=actor)
            return finish("cancelled")
        return finish("done_with_errors" if errors else "done", draft_id)
    except Exception:  # noqa: BLE001 - the log must say that the run ended
        log.exception("research run failed")
        return finish("failed")


def select_shown(passages: dict[tuple, dict], capacity: int) -> tuple[list[tuple], list[tuple]]:
    """Which contexts the model is shown, and which are left out, by a fixed rule.

    If both roles have contexts, each gets a place: the counter role up to half of the capacity, the support role
    the rest, and any capacity left over is filled from whichever role still has contexts. Inside a role the queries
    take turns (the first hit of each query, then the second ...), so no query crowds out the others, and a context
    found twice counts once. The chosen contexts keep their original order, so the same input always gives the same
    selection. Returns (shown, left_out), both as lists of (key, passage) in original order."""
    def ranked(role: str) -> list[tuple]:
        by_query: dict[str, list[tuple]] = {}
        for key, v in passages.items():
            for link in v["links"]:
                if link["role"] == role and key not in by_query.setdefault(link["query"], []):
                    by_query[link["query"]].append(key)
        order, turn = [], 0
        while any(turn < len(keys) for keys in by_query.values()):
            order += [keys[turn] for keys in by_query.values() if turn < len(keys)]
            turn += 1
        return list(dict.fromkeys(order))

    support, counter = ranked("support"), ranked("counter")
    chosen: dict[tuple, None] = {}

    def take(keys: list[tuple], limit: int) -> None:
        for key in keys:
            if len(chosen) >= limit:
                return
            chosen.setdefault(key)

    if support and counter and capacity >= 2:
        take(counter, min(len(counter), capacity // 2))
        take(support, capacity)
    else:
        take(support + counter, capacity)
    take(counter + support, capacity)  # leftover capacity
    shown = [(k, v) for k, v in passages.items() if k in chosen]
    return shown, [(k, v) for k, v in passages.items() if k not in chosen]


def step_scope(detail: dict) -> dict:
    """What a logged search step says about its snapshot. Steps from before this was recorded say "not recorded";
    the current version is never put in their place."""
    version = detail.get("corpus_version")
    return {"corpus_version": version[:12] if version else "not recorded",
            "corpus_seq": detail["corpus_seq"] if detail.get("corpus_seq") is not None else "not recorded"}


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
    """The quotations of a summary that stand in none of the passages, by the chat's own rule (`dhra.citations`)."""
    return [q for q in quoted_spans(summary) if not verbatim(q, passages)]


def report(repo, planned, passages, criticism, publications, summary, check, unverified, empty, errors, model_input=None, scopes=None,
           failed=None) -> str:
    lines = [f"Research run: {planned['objective']}", f"(report written against corpus version {repo.corpus_version().manifest_hash[:12]})", ""]
    if summary:
        lines += ["MODEL SUMMARY (a proposal; check every sentence against its passage)", summary.strip(), "", "CHECKS"]
        lines += [f"  cited {c['locator']}: {c['status']}" for c in check["cited"]]
        lines += [f"  cites a passage it was never shown: {u} ({check.get('unknown_reasons', {}).get(u, 'not shown')})" for u in check["unknown"]]
        if check.get("no_valid_citation"):
            lines.append("  no valid place is cited: none of this summary is evidence; it is a draft")
        lines += [f"  sentence without citation: {u}" for u in check["uncited"]]
        lines += [f"  quotation not found in the passages: {q}" for q in unverified]
        lines.append("")
    printed: set[tuple] = set()  # a passage's text appears once; a later section refers back to it
    for role, title in (("support", "PASSAGES FOUND"), ("counter", "POSSIBLE COUNTER-EVIDENCE (found by counter phrases; read it)")):
        lines.append(title)
        found = [(k, v) for k, v in passages.items() if any(l["role"] == role for l in v["links"])]
        for key, v in found:
            i, r, s, e = key
            mine = [l for l in v["links"] if l["role"] == role]
            via = "; ".join(f'"{l["query"]}" at {l["start"]}-{l["end"]}' for l in mine)
            if key in printed:
                lines.append(f"  [{i}/{r}:{s}-{e}] also found by: {via} (text shown above)")
            else:
                printed.add(key)
                lines.append(f"  [{i}/{r}:{s}-{e}] ({via}) {' '.join(v['text'].split())}")
        if not found:
            lines.append("  none")
        lines.append("")
    if scopes:
        lines.append("SEARCHES (each one against the corpus snapshot it ran on)")
        for x in scopes:
            tail = f", limited to {PASSAGES_PER_QUERY}: more may exist" if x["limited"] else ""
            lines.append(f"  {x['role']} \"{x['query']}\": {x['count']} result(s){tail}; searched against corpus version "
                         f"{(x['version'] or '')[:12]} (event {x['seq']})")
        if len({x["scope"] for x in scopes}) > 1:
            lines.append("  WARNING: the queries were searched against different content (sources were added, removed or "
                         "excluded while the run was working). The results are not one search. No summary was written; "
                         "approve a new run to search one body of content.")
        zero: dict[str, list[str]] = {}
        for x in scopes:
            if not x["count"] and x["absence"]:
                zero.setdefault(x["absence"], []).append(x["query"])
        for note, qs in zero.items():
            lines.append(f"  no match for {', '.join(qs)}: {note}")
        lines.append("")
    lines.append("SOURCES AND WHAT IS NOT RECORDED ABOUT THEM")
    lines += [f"  {c['item_id']} ({c['source_id']}): {', '.join(c['gaps']) or 'nothing obvious missing'}" for c in criticism] or ["  none"]
    if publications:
        lines += ["", "CATALOGUE RECORDS (not evidence; not read)", *(f"  {p}" for p in publications)]
    if model_input:
        lines += ["", f"model input: {model_input['state']}"]
        if "shown" in model_input:
            lines += [f"  shown to the model: {model_input['shown']} (counter-phrase passages get a reserved share)",
                      f"  left out for capacity: {model_input['left_out']}"]
    lines += ["", "WHAT THIS RUN DID NOT ESTABLISH",
              f"  phrases without any result: {', '.join(empty) or 'none'}",
              f"  phrases whose search failed: {', '.join(failed or []) or 'none'}",
              "  literal phrases only: other wording, languages and unread sources are not covered",
              "  no claim was assessed and no independence of sources was judged"]
    lines += [f"  error: {e}" for e in errors]
    return "\n".join(lines)
