"""The literature discovery page. Search results are not stored; what the
researcher saves is."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote_plus

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from dhra.discovery import enabled_providers, search
from dhra.discovery.export import FORMATS
from dhra.discovery.model import TYPES, Record
from dhra.discovery.saved import remove, save, saved
from dhra.repo import DHRARepo
from dhra.web.security import AttemptLimiter

_LINKS = (("Crossref", "https://search.crossref.org/?q={}"), ("OpenAlex", "https://openalex.org/works?search={}"),
          ("swisscovery", "https://swisscovery.slsp.ch/discovery/search?vid=41SLSP_NETWORK:VU1_UNION&query=any,contains,{}"),
          ("BASE", "https://www.base-search.net/Search/Results?lookfor={}"))


@dataclass
class DiscoveryContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    writing: Callable[[DHRARepo], Any]
    require_room: Callable[..., None]
    actor: Callable[..., str]
    who: Callable[[Request], str]


def register_discovery_routes(app: FastAPI, d: DiscoveryContext) -> None:
    enabled_providers()  # a typo in the operator's configuration stops the start
    per_person = AttemptLimiter(30, 60 * 60)

    def page(request: Request, *, query: str = "", result: Any = None, filters: dict | None = None, error: str = "",
             status: int = 200) -> Response:
        repo = d.current_repo(request)
        kept = saved(repo)
        return d.templates.TemplateResponse(request, "discovery.html", d.ctx(
            "discovery", request, query=query, result=result, filters=filters or {}, error=error, types=TYPES,
            providers=enabled_providers(), saved=kept, saved_ids={r.record_id for r in kept},
            links=[(name, url.format(quote_plus(query))) for name, url in _LINKS] if query else [],
            as_json=lambda r: json.dumps(r.to_dict(), ensure_ascii=False)), status_code=status)

    @app.get("/discovery", response_class=HTMLResponse)
    def discovery(request: Request) -> Response:
        return page(request)

    @app.post("/discovery/search", response_class=HTMLResponse)
    def discovery_search(request: Request, query: str = Form(...), provider: list[str] = Form([]), year_from: str = Form(""),
                         year_to: str = Form(""), record_type: str = Form("")) -> Response:
        repo = d.current_repo(request)
        chosen = [p for p in enabled_providers() if not provider or p.id in provider]
        filters = {"year_from": year_from, "year_to": year_to, "record_type": record_type, "provider": provider}
        if not chosen:
            return page(request, query=query[:500], filters=filters)
        who = d.who(request)
        if per_person.blocked(who):
            return page(request, query=query[:500], filters=filters, error="limit", status=429)
        per_person.record(who)
        d.require_room(request, repo, new_text=len(query[:500].encode()) * len(chosen))
        try:
            years = {k: int(v) if v.strip() else None for k, v in (("year_from", year_from), ("year_to", year_to))}
            with d.writing(repo):
                result = search(repo, query, providers=chosen, record_type=record_type if record_type in TYPES else "", **years)
        except ValueError:
            return page(request, query=query[:500], filters=filters, error="input", status=400)
        return page(request, query=query, result=result, filters=filters)

    @app.post("/discovery/save")
    def discovery_save(request: Request, record: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        repo = d.current_repo(request)
        if len(record) > 30_000:
            raise HTTPException(status_code=400, detail="record too large")
        try:
            parsed = Record.from_dict(json.loads(record))
        except (ValueError, RecursionError) as exc:
            raise HTTPException(status_code=400, detail="not a bibliographic record") from exc
        d.require_room(request, repo, new_text=len(record.encode()))
        with d.writing(repo):
            save(repo, parsed, actor=d.actor(request, actor))
        return RedirectResponse("/discovery#saved", status_code=303)

    @app.post("/discovery/remove")
    def discovery_remove(request: Request, record_id: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        repo = d.current_repo(request)
        if record_id not in {r.record_id for r in saved(repo)}:
            raise HTTPException(status_code=404, detail="not on the list")
        with d.writing(repo):
            remove(repo, record_id, actor=d.actor(request, actor))
        return RedirectResponse("/discovery#saved", status_code=303)

    @app.get("/discovery/export.{fmt}")
    def discovery_export(request: Request, fmt: str) -> Response:
        if fmt not in FORMATS:
            raise HTTPException(status_code=404, detail="unknown format")
        render, media_type = FORMATS[fmt]
        return Response(render(saved(d.current_repo(request))), media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="dhra-bibliography.{fmt}"'})
