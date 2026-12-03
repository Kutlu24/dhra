"""The Swiss compliance assistant (DSG / DSA) inside DHRA: for installations that
run their own copy of that service (for example one that answers from a model
only reachable inside the university network). DHRA asks it server-side; the
browser never talks to it. The public deployment of that service is a separate,
independent thing."""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import requests
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse

from dhra.repo import DHRARepo
from dhra.web.i18n import translate

log = logging.getLogger(__name__)
MAX_QUESTION = 2000
MAX_SOURCES = 12
DOMAINS = ("dsg", "dsa")


def service_url(environ: dict[str, str] | None = None) -> str:
    """Set by the operator (DHRA_COMPLIANCE_URL), usually a name on the internal network."""
    url = (os.environ if environ is None else environ).get("DHRA_COMPLIANCE_URL", "").strip().rstrip("/")
    return url if urlsplit(url).scheme in ("http", "https") else ""


class ComplianceError(Exception):
    """User-facing: a translation key."""


def ask(url: str, question: str, domain: str, lang: str, *, session: requests.Session | None = None) -> dict:
    try:
        reply = (session or requests.Session()).post(
            f"{url}/ask", json={"question": question, "domain": domain, "lang": lang, "top_k": 5},
            timeout=240, allow_redirects=False)
        if reply.status_code == 429:
            raise ComplianceError("compliance.busy")
        reply.raise_for_status()
        data = reply.json()
        sources = [{"label": str(s["label"])[:300], "excerpt": str(s.get("excerpt", ""))[:4000],
                    "url": link if urlsplit(link := str(s.get("source_url", ""))).scheme in ("http", "https") else ""}
                   for s in data.get("sources", [])[:MAX_SOURCES]]
        return {"answer": str(data["answer"])[:40_000], "model": str(data.get("model_used", ""))[:200], "sources": sources}
    except (requests.exceptions.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        log.warning("compliance service failed: %s", type(exc).__name__)
        raise ComplianceError("compliance.down") from exc


@dataclass
class ComplianceContext:
    templates: Any
    ctx: Callable[..., dict]
    personal_repo: Callable[[Request], DHRARepo]
    who: Callable[[Request], tuple[str, bool]]
    usage: Any
    refusal_text: Callable[..., str]
    lang: Callable[[Request], str]
    allowed: Callable[[Request], bool] = lambda request: True


def register_compliance_routes(app: FastAPI, c: ComplianceContext) -> None:
    url = service_url()
    if not url:
        return

    def page(request: Request, status: int = 200, **extra: Any) -> HTMLResponse:
        values = dict(question="", domain="dsg", result=None, error="") | extra
        return c.templates.TemplateResponse(request, "compliance.html", c.ctx("compliance", request, **values), status_code=status)

    @app.get("/compliance", response_class=HTMLResponse)
    def compliance_form(request: Request) -> HTMLResponse:
        return page(request)

    @app.post("/compliance", response_class=HTMLResponse)
    def compliance_ask(request: Request, question: str = Form(""), domain: str = Form("dsg")) -> HTMLResponse:
        if domain not in DOMAINS:
            raise HTTPException(status_code=400, detail="unknown domain")
        question = question.strip()
        if not c.allowed(request):
            return page(request, 403, error=translate(c.lang(request), "models.academic_only"))
        lang = c.lang(request)
        shown = dict(question=question[:MAX_QUESTION], domain=domain)
        if not 3 <= len(question) <= MAX_QUESTION:
            return page(request, 400, error=translate(lang, "compliance.length"), **shown)
        if c.usage is not None and (refusal := c.usage.llm(*c.who(request), characters=len(question))) is not None:
            return page(request, 429, error=c.refusal_text(request, refusal), **shown)
        c.personal_repo(request).log_tool_invocation(tool="compliance_assistant", purpose="legal_question", parameters={"domain": domain})
        try:
            result = ask(url, question, domain, "de" if lang == "de" else "en")  # the service speaks these two
        except ComplianceError as exc:
            return page(request, 502, error=translate(lang, str(exc)), **shown)
        return page(request, result=result, **shown)
