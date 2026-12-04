"""The evidence and claim graph (Master section 4) and source criticism (section 5)."""

from __future__ import annotations

import json
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from dhra import claim_graph, labels, source_criticism
from dhra.llm import ClassificationError, LLMError
from dhra.models import Locator


@dataclass
class ScholarshipContext:
    templates: Any
    ctx: Callable
    current_repo: Callable
    writing: Callable
    require_room: Callable
    actor: Callable
    llm: Callable  # raises the refusal itself
    llm_available: Callable


def _locator(raw: str) -> Locator | None:
    if not raw.strip():
        return None
    parts = [p.strip() for p in raw.split(",")]
    if len(parts) != 4:
        raise ValueError("A passage is written as item,transcription,start,end.")
    return Locator(item_id=parts[0], rep_id=parts[1], start=int(parts[2]), end=int(parts[3]))


def register_scholarship_routes(app: FastAPI, c: ScholarshipContext) -> None:
    def _write(request: Request, repo, text: str, action: Callable, *, lock: bool = True) -> None:
        c.require_room(request, repo, new_text=len(text.encode()))
        try:
            with c.writing(repo) if lock else nullcontext():
                action()
        except ClassificationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    def _graph(repo, claim: str) -> claim_graph.Graph:
        try:
            return claim_graph.build(repo, claim)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/claim-graph", response_class=HTMLResponse)
    def graph_page(request: Request, claim: str = "") -> HTMLResponse:
        graph = _graph(c.current_repo(request), claim)
        return c.templates.TemplateResponse(request, "claim_graph.html", c.ctx(
            "claim_graph", request, graph=graph, drawing=claim_graph.layout(graph), only=claim,
            query="?" + urlencode({"claim": claim}) if claim else ""))

    @app.get("/claim-graph.json")
    def graph_download(request: Request, claim: str = "") -> Response:
        repo = c.current_repo(request)
        data = claim_graph.as_dict(_graph(repo, claim), labels.locked_items(repo))
        return Response(json.dumps(data, indent=2, ensure_ascii=False), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="dhra-claim-graph.json"'})

    @app.post("/claim-graph/review")
    def review(request: Request, claim_id: str = Form(...), relation: str = Form(...), passage: str = Form(...),
               verdict: str = Form(...), note: str = Form(""), only: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        _write(request, repo, note, lambda: claim_graph.review_edge(
            repo, claim_id=claim_id, relation=relation, passage=passage, verdict=verdict, note=note, actor=c.actor(request, actor)))
        return RedirectResponse("/claim-graph" + ("?" + urlencode({"claim": only}) if only else ""), status_code=303)

    @app.get("/criticism", response_class=HTMLResponse)
    def criticism_page(request: Request, item: str = "", saved: int = -1, dropped: int = 0) -> HTMLResponse:
        repo = c.current_repo(request)
        projection = repo.projection()
        if not item:
            done = source_criticism.counts(repo)
            sources = [(i, projection.items[i].acquisition.source_id, *done.get(i, (0, 0))) for i in sorted(projection.items)]
            return c.templates.TemplateResponse(request, "criticism_index.html", c.ctx("criticism", request, sources=sources))
        if item not in projection.items:
            raise HTTPException(status_code=404, detail="no such item")
        found = source_criticism.of_item(repo, item)
        graph = claim_graph.build(repo)
        # contradictions between sources are not typed in: they are read off the claims that cite this source
        mine = {e.claim_id for e in graph.edges if graph.passages[e.passage].locator.item_id == item}
        disagreements = []
        for claim_id in sorted(mine):
            node = graph.claims[claim_id]
            others = sorted({graph.passages[e.passage].locator.item_id for e in graph.edges if e.claim_id == claim_id} - {item})
            if others and (node.assessment.contradicting or node.assessment.negating):
                disagreements.append((node, others))
        return c.templates.TemplateResponse(request, "criticism.html", c.ctx(
            "criticism", request, item=projection.items[item], found=found, fields=source_criticism.FIELDS,
            classes=source_criticism.SOURCE_CLASSES, disagreements=disagreements,
            assertions=[projection.assertions[a] for a in projection.assertions_by_item.get(item, [])],
            label=labels.item_labels(repo).get(item, ""), may_ask=c.llm_available(request), saved=saved, dropped=dropped))

    def _back(item_id: str, **more: Any) -> RedirectResponse:
        return RedirectResponse("/criticism?" + urlencode({"item": item_id, **more}), status_code=303)

    @app.post("/criticism/record")
    def record(request: Request, item_id: str = Form(...), field: str = Form(...), text: str = Form(...), grounds: str = Form(""),
               source_class: str = Form(""), passage: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        _write(request, repo, text + grounds, lambda: source_criticism.record(
            repo, item_id=item_id, field=field, text=text, grounds=grounds, source_class=source_class,
            evidence=_locator(passage), actor=c.actor(request, actor)))
        return _back(item_id)

    @app.post("/criticism/withdraw")
    def withdraw(request: Request, item_id: str = Form(...), criticism_id: str = Form(...), reason: str = Form(...),
                 actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        _write(request, repo, reason, lambda: source_criticism.withdraw(
            repo, item_id=item_id, criticism_id=criticism_id, reason=reason, actor=c.actor(request, actor)))
        return _back(item_id)

    @app.post("/criticism/decide")
    def decide(request: Request, item_id: str = Form(...), criticism_id: str = Form(...), decision: str = Form(...),
               note: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        _write(request, repo, note, lambda: source_criticism.decide(
            repo, item_id=item_id, criticism_id=criticism_id, decision=decision, note=note, actor=c.actor(request, actor)))
        return _back(item_id)

    @app.post("/criticism/suggest")
    def suggest(request: Request, item_id: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        repo = c.current_repo(request)
        client = c.llm(request)
        made: dict[str, int] = {}

        def ask() -> None:
            made["saved"], made["dropped"] = source_criticism.suggest(repo, client, item_id=item_id, actor=c.actor(request, actor))

        _write(request, repo, "", ask, lock=False)  # a slow model must not hold up other writing
        return _back(item_id, **made)
