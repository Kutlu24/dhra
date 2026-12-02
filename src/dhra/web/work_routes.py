"""Everyday research work in the browser: citing by selecting text, correcting a
transcription next to the image, and taking the work out of DHRA."""

from __future__ import annotations

import io
import shutil
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from starlette.background import BackgroundTask

from dhra.export import export_corpus
from dhra.methods_document import to_docx, to_html
from dhra.methods_export import build_methods_statement
from dhra.models import Quality
from dhra.ocr import OCRError, pdf_page_count, prepare_image, render_pdf_page
from dhra.repo import DHRARepo

MAX_CORRECTION_CHARS = 2_000_000


@dataclass
class WorkContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    writing: Callable[[DHRARepo], Any]
    require_room: Callable[..., None]
    actor: Callable[..., str]


def register_work_routes(app: FastAPI, w: WorkContext) -> None:
    def item_or_404(repo: DHRARepo, item_id: str) -> tuple[Any, Any]:
        projection = repo.projection()
        item = projection.items.get(item_id)
        if item is None:
            raise HTTPException(status_code=404, detail="no such item")
        return item, projection

    def has_picture(item: Any) -> bool:
        return item.media_type.startswith("image/") or item.media_type == "application/pdf"

    @app.get("/page/{item_id}/{number}.png")
    def page_picture(request: Request, item_id: str, number: int) -> Response:
        repo = w.current_repo(request)
        item, _ = item_or_404(repo, item_id)
        if not has_picture(item):
            raise HTTPException(status_code=404, detail="this source has no page images")
        data = repo.blobs.get(item.blob_sha256)
        try:
            if item.media_type == "application/pdf":
                if not 1 <= number <= pdf_page_count(data):
                    raise HTTPException(status_code=404, detail="no such page")
                data = render_pdf_page(data, number)
            elif number != 1:
                raise HTTPException(status_code=404, detail="no such page")
            picture, media_type = prepare_image(data)  # re-encoded: uploaded bytes are never served as they came
        except OCRError as exc:
            raise HTTPException(status_code=415, detail=str(exc)) from exc
        return Response(picture, media_type=media_type, headers={"Cache-Control": "private, max-age=600"})

    @app.get("/correct/{item_id}", response_class=HTMLResponse)
    def correct_form(request: Request, item_id: str, rep: str = "") -> HTMLResponse:
        repo = w.current_repo(request)
        item, projection = item_or_404(repo, item_id)
        rep_ids = projection.reps_by_item.get(item_id, [])
        if not rep_ids:
            raise HTTPException(status_code=404, detail="item has no representations")
        if rep and rep not in rep_ids:
            raise HTTPException(status_code=404, detail="no such transcription")
        chosen = rep or next((r for r in reversed(rep_ids) if projection.representations[r].text.strip()), rep_ids[-1])
        pages = 0
        if item.media_type.startswith("image/"):
            pages = 1
        elif item.media_type == "application/pdf":
            try:
                pages = pdf_page_count(repo.blobs.get(item.blob_sha256))
            except OCRError:
                pages = 0
        return w.templates.TemplateResponse(request, "correct.html", w.ctx(
            "sources", request, item=item, pages=pages, rep=projection.representations[chosen],
            versions=[projection.representations[r] for r in rep_ids]))

    @app.post("/correct/{item_id}")
    def correct_save(request: Request, item_id: str, parent: str = Form(...), text: str = Form(""), actor: str = Form("researcher")) -> RedirectResponse:
        repo = w.current_repo(request)
        _item, projection = item_or_404(repo, item_id)
        base = projection.representations.get(parent)
        if base is None or base.item_id != item_id:
            raise HTTPException(status_code=404, detail="no such transcription")
        text = text.replace("\r\n", "\n")
        if len(text) > MAX_CORRECTION_CHARS:
            raise HTTPException(status_code=413, detail="This text is too long.")
        if text == base.text.replace("\r\n", "\n"):
            return RedirectResponse(f"/item/{item_id}", status_code=303)
        with w.writing(repo):
            w.require_room(request, repo, new_text=len(text.encode("utf-8")))
            rep_id = repo.create_representation(
                item_id=item_id, kind="transcription", producer="manual", producer_version="1", text=text,
                parent_rep_id=parent, parameters={"corrected_by": w.actor(request, actor)[:200]},
                quality=Quality(manually_corrected=True),
            )
        return RedirectResponse(f"/locator/{item_id}/{rep_id}/0/{len(text)}", status_code=303)

    # --- taking the work out ------------------------------------------------

    @app.get("/export/corpus.zip")
    def export_zip(request: Request, sharing: int = 0) -> FileResponse:
        repo = w.current_repo(request)
        work = Path(tempfile.mkdtemp(prefix="dhra-export-"))
        try:
            bundle = export_corpus(repo.root, work / "corpus", shareable=bool(sharing))
            archive = work / "corpus.zip"
            with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
                for path in sorted(bundle.rglob("*")):
                    if path.is_file():
                        z.write(path, path.relative_to(bundle))
        except BaseException:
            shutil.rmtree(work, ignore_errors=True)
            raise
        name = "dhra-corpus-for-sharing.zip" if sharing else "dhra-corpus.zip"
        return FileResponse(archive, media_type="application/zip", filename=name,
                            background=BackgroundTask(shutil.rmtree, work, ignore_errors=True))

    @app.get("/export/methods.docx")
    def methods_word(request: Request) -> Response:
        statement = build_methods_statement(w.current_repo(request).events)
        return Response(to_docx(statement), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": 'attachment; filename="dhra-methods.docx"'})

    @app.get("/export/methods", response_class=HTMLResponse)
    def methods_page(request: Request) -> HTMLResponse:
        return HTMLResponse(to_html(build_methods_statement(w.current_repo(request).events)))
