"""The literature discovery page. Search results are not stored; what the
researcher saves is."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import quote_plus

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from dhra.discovery import debates, enabled_providers, fulltext, review, search
from dhra.importers import ingest_xml
from dhra.transcribe import text_budget
from dhra.web.import_routes import ACCESS_BASES
from dhra.discovery.citation_explorer import CitationError, check_new_citations, explore
from dhra.discovery.landscape import landscape
from dhra.discovery.planner import PlannerError, propose_queries
from dhra.discovery.export import FORMATS
from dhra.discovery.model import TYPES, Record
from dhra.discovery.saved import remove, save, saved
from dhra.llm import LLMError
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
    llm: Callable[[Request], Any]
    readable_upload: Callable[[], Any]
    max_upload: int


def register_discovery_routes(app: FastAPI, d: DiscoveryContext) -> None:
    enabled_providers()  # a typo in the operator's configuration stops the start
    per_person = AttemptLimiter(30, 60 * 60)

    def page(request: Request, *, query: str = "", result: Any = None, filters: dict | None = None, error: str = "",
             status: int = 200, proposals: list | None = None) -> Response:
        repo = d.current_repo(request)
        kept = saved(repo)
        return d.templates.TemplateResponse(request, "discovery.html", d.ctx(
            "discovery", request, proposals=proposals, query=query, result=result, filters=filters or {}, error=error, types=TYPES,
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

    def change(request: Request, act: Callable[[DHRARepo], None], size: str) -> RedirectResponse:
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=len(size.encode()))
        try:
            with d.writing(repo):
                act(repo)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse("/review", status_code=303)

    def review_view(request: Request, checked: dict | None = None, offer: dict | None = None, problem: str = "",
                    status: int = 200) -> Response:
        repo = d.current_repo(request)
        criteria, entries = review.review(repo)
        return d.templates.TemplateResponse(request, "review.html", d.ctx(
            "review", request, criteria=criteria, entries=entries, decisions=review.DECISIONS, fields=review.FIELDS,
            bases=review.BASES, citations_on=citations_on(), landscape=landscape(repo), checked=checked, offer=offer,
            problem=problem, linked=fulltext.linked(repo), access_bases=ACCESS_BASES), status_code=status)

    @app.get("/review", response_class=HTMLResponse)
    def review_page(request: Request) -> Response:
        return review_view(request)

    @app.post("/review/criteria")
    def review_criteria(request: Request, text: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        return change(request, lambda repo: review.set_criteria(repo, text, actor=d.actor(request, actor)), text)

    @app.post("/review/screen")
    def review_screen(request: Request, record_id: str = Form(...), decision: str = Form(...), reason: str = Form(""),
                      topic: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        return change(request, lambda repo: review.screen(repo, record_id, decision, reason=reason, topic=topic,
                                                          actor=d.actor(request, actor)), reason + topic)

    @app.post("/review/suggest")
    def review_suggest(request: Request, record_id: str = Form(...)) -> RedirectResponse:
        """A model's proposal from the record's metadata; it is recorded apart from decisions and decides nothing."""
        repo = d.current_repo(request)
        client = d.llm(request)
        try:
            with d.writing(repo):
                review.suggest(repo, client, record_id)
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return RedirectResponse("/review", status_code=303)

    @app.post("/review/note")
    def review_note(request: Request, record_id: str = Form(...), field: str = Form(...), text: str = Form(...),
                    basis: str = Form(...), locator: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        return change(request, lambda repo: review.add_note(repo, record_id, field=field, text=text, basis=basis,
                                                            locator=locator, actor=d.actor(request, actor)), text)

    @app.post("/review/new-citations", response_class=HTMLResponse)
    def review_new_citations(request: Request) -> Response:
        if not citations_on():
            raise HTTPException(status_code=409, detail="the OpenAlex provider is not switched on")
        who = d.who(request)
        if per_person.blocked(who):
            raise HTTPException(status_code=429, detail="too many requests")
        per_person.record(who)
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=20_000)
        with d.writing(repo):
            found, problem = check_new_citations(repo)
        return review_view(request, checked={"found": found, "problem": problem})

    @app.post("/discovery/plan", response_class=HTMLResponse)
    def discovery_plan(request: Request, question: str = Form(...)) -> Response:
        client = d.llm(request)
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=len(question[:500].encode()))
        try:
            with d.writing(repo):
                proposals = propose_queries(repo, client, question[:500])
        except PlannerError:
            return page(request, query=question[:500], error="plan", status=502)
        except LLMError:
            return page(request, query=question[:500], error="plan", status=502)
        return page(request, query=question[:500], proposals=proposals)

    @app.get("/debates", response_class=HTMLResponse)
    def debates_page(request: Request) -> Response:
        repo = d.current_repo(request)
        return d.templates.TemplateResponse(request, "debates.html", d.ctx(
            "debates", request, debates=debates.debates(repo), publications=[e.record for e in review.review(repo)[1]], bases=review.BASES))

    def debate_change(request: Request, act: Callable[[DHRARepo], Any], text: str) -> RedirectResponse:
        change(request, act, text)
        return RedirectResponse("/debates", status_code=303)

    @app.post("/debates")
    def debate_open(request: Request, question: str = Form(...), actor: str = Form("researcher")) -> RedirectResponse:
        return debate_change(request, lambda repo: debates.open_debate(repo, question, actor=d.actor(request, actor)), question)

    @app.post("/debates/{debate_id}/position")
    def debate_position(request: Request, debate_id: str, label: str = Form(...), record_id: str = Form(...), basis: str = Form(...),
                        note: str = Form(""), locator: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        return debate_change(request, lambda repo: debates.add_position(
            repo, debate_id, label=label, record_id=record_id, basis=basis, note=note, locator=locator,
            actor=d.actor(request, actor)), label + note)

    @app.post("/review/attach")
    def review_attach(request: Request, file: UploadFile, record_id: str = Form(...), access_basis: str = Form("unknown"),
                      actor: str = Form("researcher")) -> RedirectResponse:
        repo = d.current_repo(request)
        if access_basis not in ACCESS_BASES:
            raise HTTPException(status_code=400, detail="unknown access basis")
        name = (file.filename or "").lower()
        if not name.endswith((".pdf", ".txt", ".xml", ".tei")):
            raise HTTPException(status_code=400, detail="A PDF, text or TEI/XML file is expected.")
        data = file.file.read()
        if not data:
            raise HTTPException(status_code=400, detail="This file is empty.")
        d.require_room(request, repo, new_files=len(data), new_text=len(data) if name.endswith(".txt") else 0, new_source=True)

        def extracted(size: int) -> None:
            d.require_room(request, repo, new_files=len(data), new_text=size, new_source=True)

        try:
            record = fulltext.record_on_list(repo, record_id)
        except fulltext.FullTextError as exc:
            raise HTTPException(status_code=404, detail="That publication is not on the reading list.") from exc
        kwargs = {"source_id": f"literature:{record.record_id}", "access_basis": access_basis,
                  "licence_id": record.licence or None, "original_reference": record.doi or record.url or record.title}
        with d.writing(repo), d.readable_upload():
            if name.endswith(".pdf"):
                with text_budget(extracted):
                    item_id, _rep = repo.ingest_pdf(data, **kwargs)
            elif name.endswith((".xml", ".tei")):
                with text_budget(extracted):
                    item_id, _rep = ingest_xml(repo, data, **kwargs)
            else:
                item_id, _rep = repo.ingest_text(data.decode("utf-8", errors="replace"), **kwargs)
            fulltext.link(repo, record.record_id, item_id, "uploaded", actor=d.actor(request, actor))
        return RedirectResponse(f"/item/{item_id}", status_code=303)

    @app.post("/review/fulltext", response_class=HTMLResponse)
    def review_fulltext(request: Request, record_id: str = Form(...), confirm_url: str = Form(""),
                        actor: str = Form("researcher")) -> Response:
        if not citations_on():
            raise HTTPException(status_code=409, detail="the OpenAlex provider is not switched on")
        who = d.who(request)
        if per_person.blocked(who):
            raise HTTPException(status_code=429, detail="too many requests")
        per_person.record(who)
        repo = d.current_repo(request)
        d.require_room(request, repo, new_files=d.max_upload, new_text=200_000, new_source=True)
        try:
            with d.writing(repo):
                record = fulltext.record_on_list(repo, record_id)
                copies = fulltext.find_open_copies(repo, record)
                copy = next((c for c in copies if c.url == confirm_url), None)
                if copy is not None:  # approved exactly this address
                    name = d.actor(request, actor)
                    repo.grant_approval(tool=fulltext.TOOL, summary=fulltext.approval_summary(record, copy), actor=name)
                    with d.readable_upload(), text_budget(lambda size: d.require_room(request, repo, new_files=0, new_text=size, new_source=True)):
                        item_id, _rep = fulltext.acquire(repo, record, copy, max_bytes=d.max_upload, actor=name)
                    return RedirectResponse(f"/item/{item_id}", status_code=303)
        except fulltext.FullTextError as exc:
            return review_view(request, problem=str(exc), status=502 if str(exc) == "failed" else 200)
        return review_view(request, offer={"record": record, "copies": copies})

    @app.get("/review/matrix.csv")
    def review_matrix(request: Request) -> Response:
        return Response(review.matrix_csv(d.current_repo(request)), media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="dhra-evidence-matrix.csv"'})

    @app.get("/review/report.md")
    def review_report(request: Request) -> Response:
        return Response(review.report_markdown(d.current_repo(request)), media_type="text/markdown; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="dhra-literature-review.md"'})

    def citations_on() -> bool:
        return any(p.id == "openalex" for p in enabled_providers())

    def citations_view(request: Request, doi: str, direction: str, result: Any = None, error: str = "", status: int = 200) -> Response:
        return d.templates.TemplateResponse(request, "citations.html", d.ctx(
            "citations", request, doi=doi, direction=direction, result=result, error=error, citations_on=citations_on(),
            as_json=lambda r: json.dumps(r.to_dict(), ensure_ascii=False)), status_code=status)

    @app.get("/citations", response_class=HTMLResponse)
    def citations_page(request: Request, doi: str = "") -> Response:
        return citations_view(request, doi[:200], "references")

    @app.post("/citations", response_class=HTMLResponse)
    def citations_show(request: Request, doi: str = Form(...), direction: str = Form("references")) -> Response:
        doi = doi[:200]
        if not citations_on():
            return citations_view(request, doi, direction)
        who = d.who(request)
        if per_person.blocked(who):
            return citations_view(request, doi, direction, error="limit", status=429)
        per_person.record(who)
        repo = d.current_repo(request)
        d.require_room(request, repo, new_text=len(doi.encode()) * 2)
        try:
            with d.writing(repo):
                result = explore(repo, doi, direction)
        except CitationError as exc:
            return citations_view(request, doi, direction, error=str(exc), status=400 if str(exc) == "input" else 200)
        return citations_view(request, doi, direction, result=result)

    @app.get("/discovery/export.{fmt:path}")
    def discovery_export(request: Request, fmt: str) -> Response:
        if fmt not in FORMATS:
            raise HTTPException(status_code=404, detail="unknown format")
        render, media_type = FORMATS[fmt]
        return Response(render(saved(d.current_repo(request))), media_type=media_type,
                        headers={"Content-Disposition": f'attachment; filename="dhra-bibliography.{fmt}"'})
