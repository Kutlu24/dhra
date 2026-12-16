"""Search by meaning, importing many files at once, and the operator's view."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse

from dhra.importers import MAX_CANVASES_PER_RUN, ImportRefused, import_iiif, import_zip
from dhra.ocr import OCRError, page_numbers
from dhra.repo import DHRARepo
from dhra import hybrid
from dhra.rerank import RerankConfig, Reranker
from dhra.semantic import EmbedConfig, Embedder, SemanticError

ACCESS_BASES = ("public_domain", "licensed", "tdm_exception", "permission", "unknown")


@dataclass
class ImportContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    current_user: Callable[[Request], Any]
    who: Callable[[Request], tuple[str, bool]]
    repo_of: Callable[[Any], DHRARepo]
    account_store: Any
    usage: Any
    writing: Callable[[DHRARepo], Any]
    refusal_text: Callable[..., str]
    embedding: Callable[[Request], EmbedConfig | None] = None  # type: ignore[assignment]
    reranking: Callable[[Request], RerankConfig | None] = None  # type: ignore[assignment]


def is_admin(account: Any, environ: dict[str, str] | None = None) -> bool:
    """DHRA_ADMINS: account ids (shown on the account page) or proven e-mail
    addresses. Never user names, which anybody may be first to register."""
    env = os.environ if environ is None else environ
    admins = {a.strip().lower() for a in env.get("DHRA_ADMINS", "").split(",") if a.strip()}
    return account is not None and bool({account.user_id.lower(), (account.email or "").lower()} & admins)


def register_import_routes(app: FastAPI, c: ImportContext) -> None:
    _embedding_for = c.embedding or (lambda request: EmbedConfig.from_env())

    def page(request: Request, active: str, template: str, status: int = 200, **extra: Any) -> HTMLResponse:
        return c.templates.TemplateResponse(request, template, c.ctx(active, request, **extra), status_code=status)

    # --- search by meaning --------------------------------------------------

    def meaning(request: Request, q: str = "", status: int = 200, error: str = "", result: Any = None) -> HTMLResponse:
        sources = sorted({i.acquisition.source_id for i in c.current_repo(request).projection().items.values()})
        return page(request, "evidence", "meaning.html", status, q=q, error=error, result=result, sources=sources,
                    source_id=request.state.source_id if hasattr(request.state, "source_id") else "",
                    configured=_embedding_for(request) is not None)

    @app.get("/meaning", response_class=HTMLResponse)
    def meaning_form(request: Request) -> HTMLResponse:
        return meaning(request)

    @app.post("/meaning", response_class=HTMLResponse)
    def meaning_search(request: Request, q: str = Form(""), source_id: str = Form("")) -> HTMLResponse:
        config = _embedding_for(request)
        if config is None:
            raise HTTPException(status_code=404, detail="Search by meaning is not set up on this server.")
        q = q.strip()[:500]
        request.state.source_id = source_id[:500]
        if not q:
            return meaning(request, q, 400, "Enter a question or a phrase.")
        repo = c.current_repo(request)
        if c.usage is not None and (refusal := c.usage.llm(*c.who(request))) is not None:
            return meaning(request, q, 429, c.refusal_text(request, refusal))
        try:
            with c.writing(repo):  # one index run per store at a time
                rerank = c.reranking(request) if c.reranking else None
                result = hybrid.search(repo, q, embedder=Embedder(config), reranker=Reranker(rerank) if rerank else None,
                                       source_id=request.state.source_id)
        except SemanticError as exc:
            return meaning(request, q, 502, str(exc))
        return meaning(request, q, result=result)

    # --- many files at once ---------------------------------------------------

    def imports(request: Request, status: int = 200, error: str = "", report: Any = None) -> HTMLResponse:
        return page(request, "ingest", "import.html", status, error=error, report=report, bases=ACCESS_BASES,
                    max_canvases=MAX_CANVASES_PER_RUN)

    def room_for(request: Request, repo: DHRARepo) -> Callable[..., str | None]:
        def room(files: int, text: int = 0) -> str | None:
            if c.usage is None:
                return None
            refusal = c.usage.room(repo, c.who(request)[1], new_files=files, new_text=text, new_source=files > 0)
            return None if refusal is None else c.refusal_text(request, refusal)
        return room

    def checked(source_id: str, access_basis: str) -> None:
        if access_basis not in ACCESS_BASES or len(source_id) > 500:
            raise HTTPException(status_code=400, detail="invalid source details")

    @app.get("/import", response_class=HTMLResponse)
    def import_form(request: Request) -> HTMLResponse:
        return imports(request)

    @app.post("/import/zip", response_class=HTMLResponse)
    def import_archive(request: Request, file: UploadFile, source_id: str = Form("archive_upload"),
                       access_basis: str = Form("unknown"), redistributable: str = Form("")) -> HTMLResponse:
        checked(source_id, access_basis)
        repo = c.current_repo(request)
        data = file.file.read()
        try:
            with c.writing(repo):
                report = import_zip(repo, data, room=room_for(request, repo), source_id=source_id, access_basis=access_basis,
                                    redistributable={"yes": True, "no": False}.get(redistributable))
        except ImportRefused as exc:
            return imports(request, 400, str(exc))
        return imports(request, report=report)

    @app.post("/import/iiif", response_class=HTMLResponse)
    def import_manifest(request: Request, url: str = Form(...), pages: str = Form(""), access_basis: str = Form("unknown"),
                        redistributable: str = Form("")) -> HTMLResponse:
        checked("", access_basis)
        repo = c.current_repo(request)
        # fetching costs the server work: counted like the other "go and look" actions
        if c.usage is not None and (refusal := c.usage.counted("checks", *c.who(request))) is not None:
            return imports(request, 429, c.refusal_text(request, refusal))
        room = room_for(request, repo)
        try:
            with c.writing(repo):
                report = import_iiif(repo, url.strip()[:500], pages=lambda total: page_numbers(pages, total),
                                     access_basis=access_basis, room=lambda size: room(size),
                                     redistributable={"yes": True, "no": False}.get(redistributable))
        except (ImportRefused, OCRError) as exc:
            return imports(request, 400, str(exc))
        return imports(request, report=report)

    # --- operator ---------------------------------------------------------------

    @app.get("/admin", response_class=HTMLResponse)
    def admin(request: Request) -> HTMLResponse:
        if c.account_store is None or not is_admin(c.current_user(request)):
            raise HTTPException(status_code=404, detail="Not Found")
        rows = []
        for account in c.account_store.accounts():
            repo = c.repo_of(account)
            files, text = c.usage.stored(repo)
            sources = len(repo.projection().items)
            who = f"u:{account.user_id}"
            snap = c.usage.snapshot(who, c.usage.limits.exempts(account.user_id, account.email))
            rows.append({"account": account, "sources": sources, "files": files / 1048576, "text": text / 1048576,
                         "llm": c.usage.used_by("llm", who), "tier": snap["tier"], "state": snap["rows"][0]["state"],
                         "tokens": c.usage.used_by("llm_tokens", who)})
        order = {"refused": 0, "slowed": 1, "over": 2, "warn": 3}  # who needs attention first
        rows.sort(key=lambda r: (order.get(r["state"], 4), -r["llm"]))
        disk = shutil.disk_usage(c.account_store.accounts_dir)
        return page(request, "", "admin.html", rows=rows, disk_free=disk.free / 1073741824, disk_total=disk.total / 1073741824,
                    llm_total=c.usage.ledger.used("llm"), llm_limit=c.usage.limits.llm_per_day_total,
                    overview=c.usage.overview(), accounts_by_tier={t: sum(1 for r in rows if r["tier"] == t) for t in ("academic", "student", "exempt")})
