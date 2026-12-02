"""Project workspaces, people/places/dates, Zenodo and Zotero, report by mail."""

from __future__ import annotations

import logging
import smtplib
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import requests
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from dhra.delivery import full_report
from dhra.entities import accept, geojson, overview, propose_entities, proposals
from dhra.erasure import erase_item
from dhra.importers import ImportRefused, add_file, file_kind
from dhra.interchange.zotero import to_zotero_item
from dhra.llm import LLMError
from dhra.ocr import OCRError
from dhra.permissions import ActionSpec, PermissionClass, check_permission
from dhra.projects import ROLES, ProjectError, ProjectStore
from dhra.rate_limit import RateLimiter, RateLimitExceeded
from dhra.repo import DHRARepo
from dhra.source_registry import RateLimitSpec, SourceEntry
from dhra.web.i18n import translate
from dhra.zenodo import ZenodoAccessError, download_file, fetch_record_metadata
from dhra.zotero_import import ZoteroError, fetch_items, import_items

log = logging.getLogger(__name__)
PROJECT_COOKIE = "dhra_project"
# the zenodo entry of config/sources.yaml (that file is not part of an installed package)
ZENODO = SourceEntry(id="zenodo", name="Zenodo (CERN)", access="api", rate_limit=RateLimitSpec(60, 60),
                     identify_as="DHRA/0.1 (research prototype; https://github.com/Kutlu24/dhra)", bulk_download="prohibited",
                     redistribution="prohibited", tdm_basis="licensed", robots_respected=True, file_download="permitted")


@dataclass
class TeamContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    current_user: Callable[[Request], Any]
    who: Callable[[Request], tuple[str, bool]]
    account_store: Any
    projects: ProjectStore | None
    project_repo: Callable[[str], DHRARepo]
    forget_project: Callable[[str], None]
    usage: Any
    writing: Callable[[DHRARepo], Any]
    refusal_text: Callable[..., str]
    actor: Callable[..., str]
    llm: Callable[[Request], Any]
    lang: Callable[[Request], str]
    mailer: Any
    cookie_secure: Callable[[Request], bool]


def register_team_routes(app: FastAPI, c: TeamContext) -> None:
    limiter = RateLimiter()

    def page(request: Request, active: str, template: str, status: int = 200, **extra: Any) -> HTMLResponse:
        return c.templates.TemplateResponse(request, template, c.ctx(active, request, **extra), status_code=status)

    def room(request: Request, repo: DHRARepo) -> Callable[[int], str | None]:
        def check(size: int) -> str | None:
            if c.usage is None:
                return None
            refusal = c.usage.room(repo, c.who(request)[1], new_text=size, new_source=True)
            return None if refusal is None else c.refusal_text(request, refusal)
        return check

    def counted(request: Request) -> str | None:
        if c.usage is None:
            return None
        refusal = c.usage.counted("checks", *c.who(request))
        return None if refusal is None else c.refusal_text(request, refusal)

    # --- projects -----------------------------------------------------------

    def need_projects(request: Request) -> tuple[ProjectStore, Any]:
        if c.projects is None:
            raise HTTPException(status_code=404, detail="Projects need accounts.")
        user = c.current_user(request)
        if user is None:
            raise HTTPException(status_code=403, detail="Sign in first.")
        return c.projects, user

    def member(request: Request, project_id: str, *, owner: bool = False) -> tuple[ProjectStore, Any, Any]:
        store, user = need_projects(request)
        role = store.role(project_id, user.user_id)
        if role is None:
            raise HTTPException(status_code=404, detail="no such project")
        if owner and role != "owner":
            raise HTTPException(status_code=403, detail="Only an owner of the project can do this.")
        return store, user, store.get(project_id)

    def projects_view(request: Request, status: int = 200, error: str = "") -> HTMLResponse:
        store, user = need_projects(request)
        names = {a.user_id: a.username for a in c.account_store.accounts()}
        rows = []
        for project in store.of(user.user_id):
            role = project.members[user.user_id]
            sources = []
            if role == "owner":
                projection = c.project_repo(project.project_id).projection()
                sources = [(i, item.acquisition.source_id) for i, item in projection.items.items()]
            rows.append((project, role, sources))
        return page(request, "projects", "projects.html", status, rows=rows, names=names, roles=ROLES,
                    error=translate(c.lang(request), error) if error else "")

    @app.get("/projects", response_class=HTMLResponse)
    def projects_page(request: Request) -> HTMLResponse:
        return projects_view(request)

    @app.post("/projects", response_model=None)
    def project_create(request: Request, name: str = Form("")) -> Response:
        store, user = need_projects(request)
        try:
            store.create(name, user.user_id)
        except ProjectError as exc:
            return projects_view(request, 400, str(exc))
        return RedirectResponse("/projects", status_code=303)

    @app.post("/projects/switch")
    def project_switch(request: Request, project_id: str = Form("")) -> RedirectResponse:
        store, user = need_projects(request)
        response = RedirectResponse("/", status_code=303)
        if not project_id:
            response.delete_cookie(PROJECT_COOKIE)
            return response
        if store.role(project_id, user.user_id) is None:
            raise HTTPException(status_code=404, detail="no such project")
        response.set_cookie(PROJECT_COOKIE, project_id, max_age=60 * 60 * 24 * 90, httponly=True, samesite="lax",
                            secure=c.cookie_secure(request))
        return response

    @app.post("/projects/{project_id}/members", response_model=None)
    def project_member(request: Request, project_id: str, who: str = Form(""), role: str = Form("")) -> Response:
        store, _user, _project = member(request, project_id, owner=True)
        wanted = who.strip()
        # an address means whoever proved they own it, never an account that merely calls itself that
        account = (c.account_store.get_by_email(wanted) if "@" in wanted
                   else c.account_store.get_by_username(wanted) if wanted else None)
        if account is None:
            return projects_view(request, 400, "projects.no_account")
        try:
            store.set_member(project_id, account.user_id, None if role == "remove" else role)
        except ProjectError as exc:
            return projects_view(request, 400, str(exc))
        return RedirectResponse("/projects", status_code=303)

    @app.post("/projects/{project_id}/leave", response_model=None)
    def project_leave(request: Request, project_id: str) -> Response:
        store, user, _project = member(request, project_id)
        try:
            store.set_member(project_id, user.user_id, None)
        except ProjectError as exc:
            return projects_view(request, 400, str(exc))
        return RedirectResponse("/projects", status_code=303)

    @app.post("/projects/{project_id}/erase")
    def project_erase(request: Request, project_id: str, item_id: str = Form(...)) -> RedirectResponse:
        _store, user, _project = member(request, project_id, owner=True)
        repo = c.project_repo(project_id)
        with c.writing(repo):
            if not erase_item(repo, item_id=item_id, actor=user.username):
                raise HTTPException(status_code=404, detail="no such source")
        return RedirectResponse("/projects", status_code=303)

    @app.post("/projects/{project_id}/close", response_model=None)
    def project_close(request: Request, project_id: str, confirm_name: str = Form("")) -> Response:
        store, _user, project = member(request, project_id, owner=True)
        if confirm_name.strip() != project.name:
            return projects_view(request, 400, "projects.name_mismatch")
        store.close(project_id)
        c.forget_project(project_id)
        return RedirectResponse("/projects", status_code=303)

    # --- people, places, dates ------------------------------------------------

    @app.get("/entities", response_class=HTMLResponse)
    def entities_page(request: Request) -> HTMLResponse:
        return page(request, "entities", "entities.html", **overview(c.current_repo(request)))

    @app.get("/entities/places.geojson")
    def entities_geojson(request: Request) -> JSONResponse:
        return JSONResponse(geojson(c.current_repo(request)), media_type="application/geo+json",
                            headers={"Content-Disposition": 'attachment; filename="dhra-places.geojson"'})

    @app.post("/entities/propose/{item_id}")
    def entities_propose(request: Request, item_id: str) -> RedirectResponse:
        repo = c.current_repo(request)
        if item_id not in repo.projection().items:
            raise HTTPException(status_code=404, detail="no such item")
        try:
            draft_id = propose_entities(repo, c.llm(request), item_id, actor=c.actor(request, "researcher"))
        except LLMError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc
        return RedirectResponse(f"/entities/proposals/{draft_id}", status_code=303)

    def proposal_or_404(repo: DHRARepo, draft_id: str) -> dict:
        body = proposals(repo, draft_id)
        if body is None or body["item_id"] not in repo.projection().items:
            raise HTTPException(status_code=404, detail="no such proposal")
        return body

    @app.get("/entities/proposals/{draft_id}", response_class=HTMLResponse)
    def entities_review(request: Request, draft_id: str) -> HTMLResponse:
        return page(request, "entities", "entity_review.html", draft_id=draft_id,
                    body=proposal_or_404(c.current_repo(request), draft_id))

    @app.post("/entities/proposals/{draft_id}")
    async def entities_accept(request: Request, draft_id: str) -> RedirectResponse:
        repo = c.current_repo(request)
        body = proposal_or_404(repo, draft_id)
        form = await request.form()
        who = c.actor(request, str(form.get("actor") or "researcher"))[:200]
        known = {(a.predicate, a.evidence_locator) for a in repo.projection().assertions.values()}
        with c.writing(repo):
            for raw in form.getlist("take"):
                if not (str(raw).isdigit() and int(raw) < len(body["entries"])):
                    continue
                entry = body["entries"][int(raw)]
                if any(p == f"mentions_{entry['type']}" and loc and (loc.rep_id, loc.start) == (body["rep_id"], entry["start"]) for p, loc in known):
                    continue
                accept(repo, body, int(raw), value=str(form.get(f"value{raw}") or ""),
                       coordinates=str(form.get(f"point{raw}") or ""), actor=who)
        return RedirectResponse("/entities", status_code=303)

    # --- archives ---------------------------------------------------------------

    def archives(request: Request, status: int = 200, error: str = "", done: str = "", spec: Any = None) -> HTMLResponse:
        return page(request, "ingest", "archives.html", status, error=error, done=done, spec=spec)

    @app.get("/archives", response_class=HTMLResponse)
    def archives_page(request: Request) -> HTMLResponse:
        return archives(request)

    def zenodo_spec(record_id: str, filename: str) -> dict:
        if not record_id.isdigit() or len(record_id) > 12:
            raise HTTPException(status_code=400, detail="Give the number of a Zenodo record.")
        if filename and (len(filename) > 200 or file_kind(filename) is None):
            raise HTTPException(status_code=400, detail="Only text, PDF, image, XML or ZIP files can be added.")
        what = f" file {filename!r}" if filename else " (metadata only)"
        # the exact wording dhra.zenodo asks permission for
        return {"record_id": record_id, "filename": filename, "summary": f"Acquire Zenodo record {record_id}{what} from {ZENODO.id}."}

    @app.post("/archives/zenodo/preview", response_class=HTMLResponse)
    def zenodo_preview(request: Request, record_id: str = Form(""), filename: str = Form("")) -> HTMLResponse:
        return archives(request, spec=zenodo_spec(record_id.strip(), filename.strip()))

    @app.post("/archives/zenodo/approve", response_class=HTMLResponse)
    def zenodo_approve(request: Request, record_id: str = Form(""), filename: str = Form(""), token: str = Form(""),
                       decision: str = Form("")) -> HTMLResponse:
        spec = zenodo_spec(record_id.strip(), filename.strip())
        token = token.strip()
        if token and not (token.isascii() and token.isalnum() and len(token) <= 200):
            raise HTTPException(status_code=400, detail="This does not look like a Zenodo token.")
        repo = c.current_repo(request)
        who = c.actor(request, "researcher")
        if decision != "approve":
            repo.deny_approval(tool="acquire_from_zenodo", summary=spec["summary"], reason="declined in the browser", actor=who)
            return archives(request, done="archives.declined")
        if (refusal := counted(request)) is not None:
            return archives(request, 429, refusal)
        repo.grant_approval(tool="acquire_from_zenodo", summary=spec["summary"], actor=who)
        check_permission(repo, PermissionClass.ASK, ActionSpec("acquire_from_zenodo", spec["summary"], {}), actor=who)
        try:
            record = fetch_record_metadata(spec["record_id"], source=ZENODO, limiter=limiter, token=token)
            meta = record.get("metadata") or {}
            files = [f for f in record.get("files") or [] if isinstance(f, dict) and f.get("key")]
            data = b""
            if spec["filename"]:
                entry = next((f for f in files if f["key"] == spec["filename"]), None)
                if entry is None:
                    return archives(request, 404, "The record has no file of that name.")
                data = download_file(entry, source=ZENODO, limiter=limiter, token=token)
        except (ZenodoAccessError, RateLimitExceeded) as exc:
            return archives(request, 502, str(exc))
        except (requests.exceptions.RequestException, ValueError, AttributeError, KeyError, TypeError) as exc:
            log.warning("zenodo request failed: %s", type(exc).__name__)
            return archives(request, 502, "Zenodo did not answer properly (a restricted record needs your token).")
        licence = (meta.get("license") or {}).get("id") if isinstance(meta.get("license"), dict) else None
        common = dict(source_id=ZENODO.id, access_basis=ZENODO.tdm_basis, licence_id=licence, redistributable=False,
                      original_reference=f"https://zenodo.org/records/{spec['record_id']}" + (f" # {spec['filename']}" if spec["filename"] else ""))
        if not spec["filename"]:
            listing = "".join(f"\n{f['key']} ({int(f.get('size') or 0)} bytes)" for f in files[:200])
            data = ("\n\n".join(str(meta[k])[:50_000] for k in ("title", "description") if meta.get(k))
                    or f"Zenodo record {spec['record_id']}") + (f"\n\nFiles:{listing}" if listing else "")
            data = data.encode()
        with c.writing(repo):
            if (refusal := room(request, repo)(len(data))) is not None:
                return archives(request, 413, refusal)
            try:
                add_file(repo, spec["filename"] or "record.txt", data, room=room(request, repo), **common)
            except (ImportRefused, OCRError, ET.ParseError, subprocess.SubprocessError, ValueError, OSError) as exc:
                log.warning("zenodo file rejected: %s", type(exc).__name__)
                return archives(request, 400, "The file was fetched but could not be read.")
        return archives(request, done="archives.acquired")

    @app.post("/archives/zotero", response_class=HTMLResponse)
    def zotero(request: Request, library_type: str = Form("users"), library_id: str = Form(""), api_key: str = Form(""),
               start: int = Form(0)) -> HTMLResponse:
        repo = c.current_repo(request)
        if (refusal := counted(request)) is not None:
            return archives(request, 429, refusal)
        try:
            items = fetch_items(library_type, library_id.strip(), api_key.strip(), start=start)
        except ZoteroError as exc:
            return archives(request, 400, str(exc))
        with c.writing(repo):
            added, known = import_items(repo, items, library=f"{library_type}/{library_id.strip()}", room=room(request, repo))
        return page(request, "ingest", "archives.html", error="", spec=None, done="archives.zotero_done",
                    counts={"added": added, "known": known, "seen": len(items)})

    @app.get("/export/zotero.json")
    def zotero_export(request: Request) -> JSONResponse:
        projection = c.current_repo(request).projection()
        by_item: dict[str, list] = {}
        for a in projection.assertions.values():
            by_item.setdefault(a.subject_item_id, []).append(a)
        return JSONResponse([to_zotero_item(projection.items[i], by_item.get(i, [])) for i in projection.active_item_ids()],
                            headers={"Content-Disposition": 'attachment; filename="dhra-zotero.json"'})

    # --- the report by mail -----------------------------------------------------

    @app.post("/events/send", response_class=HTMLResponse)
    def report_send(request: Request) -> HTMLResponse:
        user = c.current_user(request)
        if c.mailer is None or user is None or not user.email:
            raise HTTPException(status_code=404, detail="Mail delivery needs a signed-in account with a proven e-mail address.")
        if (refusal := counted(request)) is not None:
            return page(request, "events", "message.html", 429, message=refusal)
        repo = c.current_repo(request)
        report = full_report(repo, mark_generated=False)
        try:
            c.mailer.send(user.email, "DHRA report", report)
        except (OSError, smtplib.SMTPException) as exc:
            log.warning("report mail failed: %s", type(exc).__name__)
            return page(request, "events", "message.html", 502, message=translate(c.lang(request), "archives.mail_failed"))
        return page(request, "events", "message.html", message=translate(c.lang(request), "archives.mail_sent"))
