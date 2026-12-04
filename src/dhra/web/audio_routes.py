"""Recordings: upload with the consent declaration, transcript, withdrawal."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from dhra import audio
from dhra.erasure import erase_item
from dhra.repo import DHRARepo
from dhra.transcribe import ExtractionTooLarge

log = logging.getLogger(__name__)
MAX_WAITING = 5


@dataclass
class AudioContext:
    templates: Any
    ctx: Callable[..., dict]
    current_repo: Callable[[Request], DHRARepo]
    writing: Callable[[DHRARepo], Any]
    require_room: Callable[..., None]
    actor: Callable[..., str]
    may_record: Callable[[Request], bool]
    may_erase: Callable[[Request], bool]


def register_audio_routes(app: FastAPI, a: AudioContext) -> None:
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="audio")  # one recording at a time: the model is large
    states: dict[str, str] = {}  # item_id -> "waiting" | "failed"; a restart forgets, the page offers to try again
    lock = threading.Lock()

    def transcribe(repo: DHRARepo, item_id: str, data: bytes, language: str) -> None:
        try:
            segments, producer, version = audio.transcribe_local(data, language)
            with a.writing(repo):
                audio.add_transcript(repo, item_id, segments, producer=producer, version=version)
            with lock:
                states.pop(item_id, None)
        except (audio.AudioError, ExtractionTooLarge, OSError, ValueError) as exc:
            log.warning("transcription failed: %s", type(exc).__name__)
            with lock:
                states[item_id] = "failed"
        except Exception:  # noqa: BLE001 - a worker thread must not die silently
            log.exception("transcription failed")
            with lock:
                states[item_id] = "failed"

    def start(repo: DHRARepo, item_id: str, data: bytes, language: str) -> None:
        with lock:
            if states.get(item_id) == "waiting":
                return
            if sum(s == "waiting" for s in states.values()) >= MAX_WAITING:
                raise HTTPException(status_code=429, detail="Too many recordings are waiting; try again later.")
            states[item_id] = "waiting"
        pool.submit(transcribe, repo, item_id, data, language)

    def recording_repo(request: Request) -> DHRARepo:
        if not a.may_record(request):
            raise HTTPException(status_code=403, detail="Sign in to work with recordings.")
        return a.current_repo(request)

    def page(request: Request, status: int = 200, error: str = "") -> Response:
        if not a.may_record(request):
            return a.templates.TemplateResponse(request, "audio.html", a.ctx(
                "audio", request, recordings=[], speech_languages=audio.LANGUAGES, error="", may_record=False, may_erase=False), status_code=status)
        repo = a.current_repo(request)
        projection = repo.projection()
        recordings = []
        for event in repo.events.read_all():
            if event["type"] != "consent.declared" or event["item_id"] not in projection.items:
                continue
            item_id = event["item_id"]
            reps = [r for r in projection.representations.values() if r.item_id == item_id and r.text.strip()]
            recordings.append({"item_id": item_id, "reference": projection.items[item_id].acquisition.original_reference or "",
                               "detail": event["detail"], "actor": event["actor"], "when": event["ts"][:10],
                               "text": reps[-1].text if reps else "", "rep_id": reps[-1].rep_id if reps else "",
                               "state": states.get(item_id, "")})
        return a.templates.TemplateResponse(request, "audio.html", a.ctx(
            "audio", request, recordings=recordings, speech_languages=audio.LANGUAGES, error=error, may_record=True,
            may_erase=a.may_erase(request)),
            status_code=status)

    @app.get("/audio", response_class=HTMLResponse)
    def audio_page(request: Request) -> Response:
        return page(request)

    @app.post("/audio", response_model=None)
    def audio_add(request: Request, file: UploadFile, consent: str = Form(""), consent_detail: str = Form(""),
                  reference: str = Form(""), language: str = Form(""), actor: str = Form("researcher")) -> Response:
        if language not in audio.LANGUAGES:
            raise HTTPException(status_code=400, detail="unknown language")
        repo = recording_repo(request)
        data = file.file.read()
        a.require_room(request, repo, new_files=len(data), new_text=200_000, new_source=True)
        try:
            with a.writing(repo):
                item_id = audio.add_recording(repo, data, consent=consent == "yes", consent_detail=consent_detail,
                                              reference=reference, actor=a.actor(request, actor))
        except audio.AudioError as exc:
            return page(request, 400, str(exc))
        start(repo, item_id, data, language)
        return RedirectResponse("/audio", status_code=303)

    @app.post("/audio/{item_id}/transcribe")
    def audio_again(request: Request, item_id: str, language: str = Form("")) -> RedirectResponse:
        repo = recording_repo(request)
        item = repo.projection().items.get(item_id)
        if item is None or audio.consent(repo, item_id) is None:
            raise HTTPException(status_code=404, detail="no such recording")
        a.require_room(request, repo, new_text=200_000)
        start(repo, item_id, repo.blobs.get(item.blob_sha256), language if language in audio.LANGUAGES else "")
        return RedirectResponse("/audio", status_code=303)

    @app.post("/audio/{item_id}/withdraw", response_model=None)
    def audio_withdraw(request: Request, item_id: str, confirm: str = Form(""), actor: str = Form("researcher")) -> Response:
        if not a.may_erase(request):
            raise HTTPException(status_code=403, detail="In a shared project only its owner may erase a source.")
        if confirm != "yes":
            return page(request, 400, "Tick the box to confirm the deletion.")
        repo = recording_repo(request)
        if audio.consent(repo, item_id) is None:
            raise HTTPException(status_code=404, detail="no such recording")
        with a.writing(repo):
            erase_item(repo, item_id=item_id, actor=a.actor(request, actor))
        with lock:
            states.pop(item_id, None)
        return RedirectResponse("/audio", status_code=303)
