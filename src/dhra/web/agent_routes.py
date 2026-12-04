"""Research runs: plan, approve, watch, cancel."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from dhra import agent
from dhra.drafting import approve_draft, list_drafts, reject_draft
from dhra.llm import LLMError
from dhra.repo import DHRARepo

log = logging.getLogger(__name__)
MAX_WAITING = 5


@dataclass
class AgentContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    writing: Callable[[DHRARepo], Any]
    require_room: Callable[..., None]
    actor: Callable[..., str]
    llm: Callable[[Request], Any]  # the model for this person and task, or HTTPException
    llm_available: Callable[[Request], bool]
    catalogues: Callable[[], list]  # enabled discovery providers
    may_continue: Callable[[Request, DHRARepo], Callable[[], bool]]


def register_agent_routes(app: FastAPI, a: AgentContext) -> None:
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research-run")
    active: set[str] = set()
    lock = threading.Lock()

    def page(request: Request, status: int = 200, error: str = "", form: dict | None = None) -> Response:
        repo = a.current_repo(request)
        drafts = {d.draft_id: d for d in list_drafts(repo, kinds=("research_run",))}
        shown = []
        for run_id, run in reversed(list(agent.runs(repo).items())):
            if run["finished"] is not None:
                state = run["finished"]["state"]
            elif run["approved"] is None:
                state = "planned"
            else:
                state = "running" if run_id in active else "interrupted"
            shown.append({"id": run_id, "state": state, **run, "draft": drafts.get((run["finished"] or {}).get("draft_id", ""))})
        return a.templates.TemplateResponse(request, "runs.html", a.ctx(
            "runs", request, runs=shown, error=error, form=form or {}, model=a.llm_available(request),
            catalogues=[p.id for p in a.catalogues()], limits=agent.Limits()), status_code=status)

    def lines(text: str) -> list[str]:
        return [line for line in text.splitlines() if line.strip()]

    @app.get("/runs", response_class=HTMLResponse)
    def runs_page(request: Request) -> Response:
        return page(request)

    @app.post("/runs/propose", response_class=HTMLResponse)
    def runs_propose(request: Request, objective: str = Form(...)) -> Response:
        client = a.llm(request)
        try:
            queries, counter = agent.propose_plan(a.current_repo(request), client, objective[:500])
        except (agent.AgentError, LLMError) as exc:
            return page(request, 502, str(exc), {"objective": objective})
        return page(request, form={"objective": objective, "queries": "\n".join(queries), "counter": "\n".join(counter)})

    @app.post("/runs", response_model=None)
    def runs_plan(request: Request, objective: str = Form(...), queries: str = Form(""), counter_queries: str = Form(""),
                  model_calls: int = Form(1), tokens: int = Form(40_000), seconds: int = Form(600),
                  actor: str = Form("researcher")) -> Response:
        repo = a.current_repo(request)
        a.require_room(request, repo, new_text=len(objective) + len(queries) + len(counter_queries))
        try:
            with a.writing(repo):
                agent.plan(repo, objective=objective, queries=lines(queries), counter_queries=lines(counter_queries),
                           limits=agent.Limits(model_calls, tokens, seconds), actor=a.actor(request, actor))
        except agent.AgentError as exc:
            return page(request, 400, str(exc), {"objective": objective, "queries": queries, "counter": counter_queries})
        return RedirectResponse("/runs", status_code=303)

    @app.post("/runs/{run_id}/approve", response_model=None)
    def runs_approve(request: Request, run_id: str, use_model: str = Form(""), catalogue: list[str] = Form([]),
                     actor: str = Form("researcher")) -> Response:
        repo = a.current_repo(request)
        if run_id not in agent.runs(repo):
            raise HTTPException(status_code=404, detail="no such research run")
        a.require_room(request, repo, new_text=200_000)
        client = a.llm(request) if use_model == "yes" else None
        providers = [p for p in a.catalogues() if p.id in catalogue]
        who = a.actor(request, actor)
        allowed = a.may_continue(request, repo)

        def ask_catalogues(query: str, task: str) -> list:
            from dhra.discovery.search import search

            return search(repo, query, providers=providers, rows=5, task=task).records

        with lock:
            if run_id in active:
                return RedirectResponse("/runs", status_code=303)
            if len(active) >= MAX_WAITING:
                raise HTTPException(status_code=429, detail="Too many research runs are waiting; try again later.")
            active.add(run_id)
        try:
            with a.writing(repo):
                agent.approve(repo, run_id, use_model=client is not None, catalogues=[p.id for p in providers], actor=who)
        except Exception:
            active.discard(run_id)
            raise

        def work() -> None:
            try:
                agent.execute(repo, run_id, client=client, catalogue=ask_catalogues if providers else None, still_allowed=allowed)
            except Exception:  # noqa: BLE001 - a worker thread must not die silently
                log.exception("research run failed")
            finally:
                active.discard(run_id)

        pool.submit(work)
        return RedirectResponse("/runs", status_code=303)

    @app.post("/runs/{run_id}/decide")
    def runs_decide(request: Request, run_id: str, decision: str = Form(...), reason: str = Form(""),
                    actor: str = Form("researcher")) -> RedirectResponse:
        repo = a.current_repo(request)
        draft_id = ((agent.runs(repo).get(run_id) or {}).get("finished") or {}).get("draft_id", "")
        if not draft_id or decision not in ("accept", "reject"):
            raise HTTPException(status_code=404, detail="no report to decide on")
        a.require_room(request, repo, new_text=len(reason))
        with a.writing(repo):
            if decision == "accept":
                approve_draft(repo, draft_id=draft_id, actor=a.actor(request, actor))
            else:
                reject_draft(repo, draft_id=draft_id, reason=reason[:500], actor=a.actor(request, actor))
        return RedirectResponse("/runs", status_code=303)

    @app.post("/runs/{run_id}/cancel")
    def runs_cancel(request: Request, run_id: str, actor: str = Form("researcher")) -> RedirectResponse:
        repo = a.current_repo(request)
        try:
            agent.cancel(repo, run_id, actor=a.actor(request, actor))
        except agent.AgentError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return RedirectResponse("/runs", status_code=303)
