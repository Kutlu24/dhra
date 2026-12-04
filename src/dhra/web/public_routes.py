"""Guided demonstration, methodology and benchmark pages.

On the open read-only demo they appear only when the operator has opened the
public launch gate (DHRA_PUBLIC_PAGES=1; Master sections 24, 25, 87).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response

from dhra import demo as demonstration
from dhra.evidence import search

PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def register_public_routes(app: FastAPI, *, templates: Any, ctx: Callable[..., dict], lang: Callable[[Request], str], open_to_all: bool) -> None:
    def shown() -> bool:
        return open_to_all or os.environ.get("DHRA_PUBLIC_PAGES") == "1"

    templates.env.globals["public_pages"] = shown

    def gate() -> None:
        if not shown():
            raise HTTPException(status_code=404)

    def page(request: Request, active: str, template: str, **extra: Any) -> Response:
        return templates.TemplateResponse(request, template, ctx(active, request, **extra))

    @app.get("/demo", response_class=HTMLResponse)
    def demo_page(request: Request, q: str = "") -> Response:
        gate()
        d = demonstration.instance()
        q = q.strip()[:100]
        live = search(d.repo, q).evidence if q else None
        names = {s["item_id"]: s["title"] for s in d.sources}
        return page(request, "demo", "demo.html", d=d, q=q, live=live, names=names, question=demonstration.QUESTION,
                    seminar=demonstration.SEMINAR)

    @app.get("/demo/presentation.pptx")
    def demo_presentation(request: Request) -> Response:
        gate()
        return Response(demonstration.presentation(demonstration.instance()), media_type=PPTX,
                        headers={"Content-Disposition": 'attachment; filename="dhra-demonstration-lexington.pptx"'})

    @app.get("/methodology", response_class=HTMLResponse)
    def methodology(request: Request) -> Response:
        gate()
        return page(request, "methodology", {"de": "methodology_de.html", "it": "methodology_it.html"}.get(lang(request), "methodology.html"))

    @app.get("/benchmark", response_class=HTMLResponse)
    def benchmark_page(request: Request) -> Response:
        gate()
        return page(request, "benchmark", "benchmark.html")
