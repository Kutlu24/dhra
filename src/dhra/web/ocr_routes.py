"""Web routes for reading page images (OCR/HTR), the job list and a person's
own model connections."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from dhra.connections import ConnectionStore, local_secret
from dhra.ocr import (
    DEFAULT_ANTHROPIC_MODEL,
    MAX_PAGES,
    Engine,
    OCRError,
    TesseractEngine,
    load_ocr_profiles,
    page_numbers,
    pdf_page_count,
    tesseract_languages,
)
from dhra.ocr_jobs import JobManager
from dhra.repo import DHRARepo


@dataclass
class OCRContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    personal_repo: Callable[[Request], DHRARepo]
    may_write: Callable[[str, DHRARepo], bool]
    current_user: Callable[[Request], Any]
    may_use: Callable[[Request, str], bool]
    who: Callable[[Request], tuple[str, bool]]
    usage: Any
    writing: Callable[[DHRARepo], Any]
    refusal_text: Callable[..., str]
    actor: Callable[..., str]
    jobs: JobManager
    account_store: Any
    secret: str | None


def register_ocr_routes(app: FastAPI, o: OCRContext) -> None:
    def owner(request: Request) -> str:
        if o.account_store is None:
            return "local"
        return o.who(request)[0]

    def store_for(request: Request) -> ConnectionStore | None:
        """None where keys must not be kept: for visitors of a multi-user
        installation who are not signed in (they share one store, so a key saved
        there would be anybody's), and on such an installation without a
        configured secret."""
        if o.account_store is not None and (o.current_user(request) is None or not o.secret):
            return None
        repo = o.personal_repo(request)
        try:
            return ConnectionStore(repo.root, o.secret or local_secret(repo.root))
        except OCRError as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    def need_store(request: Request) -> ConnectionStore:
        store = store_for(request)
        if store is None:
            detail = "Sign in to use your own API key."
            if o.account_store is not None and not o.secret:
                detail = "Own API keys are switched off: the operator has to set DHRA_SESSION_SECRET."
            raise HTTPException(status_code=403, detail=detail)
        return store

    def readable_item(repo: DHRARepo, item_id: str) -> Any:
        item = repo.projection().items.get(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="no such item")
        if not (item.media_type.startswith("image/") or item.media_type == "application/pdf"):
            raise HTTPException(status_code=400, detail="Only images and PDF files can be read.")
        return item

    def page(request: Request, template: str, status: int = 200, **extra: Any) -> HTMLResponse:
        return o.templates.TemplateResponse(request, template, o.ctx("reading", request, **extra), status_code=status)

    def read_page(request: Request, item_id: str, status: int = 200, error: str = "") -> HTMLResponse:
        repo = o.current_repo(request)
        item = readable_item(repo, item_id)
        pages = 1
        if item.media_type == "application/pdf":
            try:
                pages = pdf_page_count(repo.blobs.get(item.blob_sha256))
            except OCRError as exc:
                error, status = error or str(exc), 400 if status == 200 else status
        store = store_for(request)
        return page(request, "ocr.html", status, item=item, pages=pages, max_pages=MAX_PAGES, error=error,
                    tesseract=tesseract_languages(), profiles=[p for p in load_ocr_profiles() if o.may_use(request, p.id)],
                    connections=store.list() if store else [], may_connect=store is not None)

    @app.get("/ocr/{item_id}", response_class=HTMLResponse)
    def ocr_form(request: Request, item_id: str) -> HTMLResponse:
        return read_page(request, item_id)

    @app.post("/ocr/{item_id}", response_model=None)
    def ocr_start(
        request: Request,
        item_id: str,
        engine: str = Form(...),
        languages: str = Form("eng"),
        pages: str = Form(""),
        hint: str = Form(""),
        consent: str = Form(""),
    ) -> HTMLResponse | RedirectResponse:
        repo = o.current_repo(request)
        item = readable_item(repo, item_id)
        who, exempt = o.who(request) if o.account_store is not None else ("local", True)
        before_page = None
        try:
            kind, _, ref = engine.partition(":")
            chosen: Engine
            if kind == "tesseract":
                chosen = TesseractEngine(languages.strip())
            elif kind == "server":
                profile = next((p for p in load_ocr_profiles() if p.id == ref and o.may_use(request, p.id)), None)
                if profile is None:
                    raise OCRError("Unknown model.")
                chosen = profile.engine()
                if o.usage is not None:
                    # the operator pays for these: every page counts as a model request
                    def before_page(request=request, who=who, exempt=exempt) -> str | None:
                        refusal = o.usage.llm(who, exempt)
                        return None if refusal is None else o.refusal_text(request, refusal)
            elif kind == "own":
                chosen = need_store(request).engine(ref)
            else:
                raise OCRError("Unknown engine.")
            if chosen.external and consent != "1":
                raise OCRError("Please confirm that the page images may be sent to this service.")
            total = pdf_page_count(repo.blobs.get(item.blob_sha256)) if item.media_type == "application/pdf" else 1
            numbers = page_numbers(pages, total)

            room = still_allowed = None
            if o.usage is not None:
                def room(size: int, request=request, repo=repo, exempt=exempt) -> str | None:
                    refusal = o.usage.room(repo, exempt, new_text=size)
                    return None if refusal is None else o.refusal_text(request, refusal)
            account = o.current_user(request) if o.account_store is not None else None
            if account is not None:
                def still_allowed(user_id=account.user_id, repo=repo) -> bool:
                    return o.account_store.get_by_id(user_id) is not None and o.may_write(user_id, repo)
            o.jobs.submit(owner=owner(request), repo=repo, item_id=item_id, engine=chosen, pages=numbers, hint=hint[:300],
                          before_page=before_page, writing=lambda: o.writing(repo), room=room, still_allowed=still_allowed)
        except OCRError as exc:
            return read_page(request, item_id, 400, str(exc))
        return RedirectResponse("/jobs", status_code=303)

    @app.get("/jobs", response_class=HTMLResponse)
    def jobs_page(request: Request) -> HTMLResponse:
        repo = o.current_repo(request)
        projection = repo.projection()
        jobs = o.jobs.list(owner(request))
        labels = {j.item_id: projection.items[j.item_id].acquisition.source_id for j in jobs if j.item_id in projection.items}
        unread = [
            item for item_id, item in projection.items.items()
            if (item.media_type.startswith("image/") or item.media_type == "application/pdf")
            and not any(projection.representations[r].text.strip() for r in projection.reps_by_item.get(item_id, []))
        ]
        return page(request, "jobs.html", jobs=jobs, labels=labels, unread=unread,
                    running=any(j.state in ("queued", "running") for j in jobs))

    @app.post("/jobs/{job_id}/cancel")
    def job_cancel(request: Request, job_id: str) -> RedirectResponse:
        if not o.jobs.cancel(owner(request), job_id):
            raise HTTPException(status_code=404, detail="no such job")
        return RedirectResponse("/jobs", status_code=303)

    def connections_view(request: Request, status: int = 200, error: str = "") -> HTMLResponse:
        store = store_for(request)
        return page(request, "connections.html", status, error=error, may_connect=store is not None,
                    connections=store.list() if store else [], default_model=DEFAULT_ANTHROPIC_MODEL)

    @app.get("/connections", response_class=HTMLResponse)
    def connections_page(request: Request) -> HTMLResponse:
        return connections_view(request)

    @app.post("/connections", response_model=None)
    def connections_add(
        request: Request,
        label: str = Form(""),
        kind: str = Form("anthropic"),
        api_key: str = Form(""),
        model: str = Form(""),
        base_url: str = Form(""),
    ) -> HTMLResponse | RedirectResponse:
        store = need_store(request)
        try:
            store.add(label=label, kind=kind, api_key=api_key, model=model, base_url=base_url)
        except OCRError as exc:
            return connections_view(request, 400, str(exc))
        return RedirectResponse("/connections", status_code=303)

    @app.post("/connections/{connection_id}/remove")
    def connections_delete(request: Request, connection_id: str) -> RedirectResponse:
        need_store(request).remove(connection_id)
        return RedirectResponse("/connections", status_code=303)
