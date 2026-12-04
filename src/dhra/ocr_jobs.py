"""Background OCR/HTR runs: one page after another, with progress.

Jobs live in memory only. What a job produced is in the event log like any
other transcription; a job interrupted by a restart is simply gone and can be
started again.
"""

from __future__ import annotations

import hashlib
import json
import logging
import secrets
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from dhra import labels
from dhra.models import Quality
from dhra.ocr import Engine, OCRError, build_prompt, pdf_page_count, prepare_image, render_pdf_page
from dhra.repo import DHRARepo

log = logging.getLogger(__name__)

MAX_ACTIVE_PER_OWNER = 3
MAX_ACTIVE_TOTAL = 30
KEEP_FINISHED = 200
ACTIVE = ("queued", "running")


@dataclass
class Job:
    id: str
    owner: str
    item_id: str
    producer: str
    pages: list[int]
    created: str
    state: str = "queued"  # queued, running, done, partial, failed, cancelled
    done: int = 0
    message: str = ""
    rep_id: str = ""
    cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def total(self) -> int:
        return len(self.pages)


class JobManager:
    def __init__(self, workers: int = 2):
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ocr")
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def list(self, owner: str) -> list[Job]:
        with self._lock:
            return sorted((j for j in self._jobs.values() if j.owner == owner), key=lambda j: j.created, reverse=True)

    def cancel(self, owner: str, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None or job.owner != owner:
            return False
        job.cancel.set()
        return True

    def cancel_owner(self, owner: str) -> None:
        for job in self.list(owner):
            job.cancel.set()

    def submit(
        self,
        *,
        owner: str,
        repo: DHRARepo,
        item_id: str,
        engine: Engine,
        pages: list[int],
        hint: str = "",
        before_page: Callable[[], str | None] | None = None,
        writing: Callable[[], Any] = nullcontext,
        room: Callable[[int], str | None] | None = None,
        still_allowed: Callable[[], bool] | None = None,
    ) -> Job:
        """`before_page` returns why the next page may not be read (a usage
        limit), or None. `room` the same for storing that many bytes of text."""
        with self._lock:
            active = [j for j in self._jobs.values() if j.state in ACTIVE]
            if sum(j.owner == owner for j in active) >= MAX_ACTIVE_PER_OWNER or len(active) >= MAX_ACTIVE_TOTAL:
                raise OCRError("Too many reading jobs are waiting; try again when one has finished.")
            finished = sorted((j for j in self._jobs.values() if j.state not in ACTIVE), key=lambda j: j.created)
            for old in finished[: max(0, len(finished) - KEEP_FINISHED)]:
                del self._jobs[old.id]
            job = Job(secrets.token_hex(8), owner, item_id, engine.producer, pages,
                      datetime.now(timezone.utc).isoformat(timespec="seconds"))
            self._jobs[job.id] = job
        self._pool.submit(self._run, job, repo, engine, hint, before_page, writing, room, still_allowed)
        return job

    def _run(self, job: Job, repo: DHRARepo, engine: Engine, hint: str, before_page, writing, room, still_allowed) -> None:
        try:
            self._read(job, repo, engine, hint, before_page, writing, room, still_allowed)
        except OCRError as exc:
            job.state, job.message = "failed", str(exc)
        except Exception:  # noqa: BLE001 - a worker thread must not die silently
            log.exception("OCR job %s failed", job.id)
            job.state, job.message = "failed", "The job failed unexpectedly; the server log has the details."

    def _read(self, job: Job, repo: DHRARepo, engine: Engine, hint: str, before_page, writing, room, still_allowed) -> None:
        if job.cancel.is_set():
            job.state = "cancelled"
            return
        job.state = "running"
        item = repo.projection().items.get(job.item_id)
        if item is None:
            raise OCRError("The source no longer exists.")
        if engine.external:
            config = getattr(getattr(engine, "_client", None), "config", None)
            where = labels.destination(getattr(config, "base_url", ""), getattr(config, "location", ""))
            label = labels.item_labels(repo).get(job.item_id, "")
            if not labels.allowed(label, where):
                raise OCRError(f"This source is classified {label!r} and may not be sent to an {where} model. Nothing was sent.")
        data = repo.blobs.get(item.blob_sha256)
        is_pdf = item.media_type == "application/pdf"
        if is_pdf:
            pdf_page_count(data)

        texts: list[tuple[int, str]] = []
        versions: list[str] = []
        truncated: list[int] = []
        stopped = ""
        for page in job.pages:
            if job.cancel.is_set():
                stopped = "cancelled"
                break
            if before_page is not None and (refusal := before_page()) is not None:
                stopped = refusal
                break
            try:
                image, media_type = prepare_image(render_pdf_page(data, page) if is_pdf else data)
                if engine.external:
                    prompt = build_prompt(hint)
                    repo.log_model_invocation(
                        model=engine.producer, purpose="ocr",
                        prompt_sha256=hashlib.sha256(prompt.encode("utf-8") + image).hexdigest(),
                        parameters={"item_id": job.item_id, "page": page},
                    )
                reading = engine.read_page(image, media_type, hint)
            except OCRError as exc:
                stopped = str(exc)
                break
            texts.append((page, reading.text))
            if reading.model_version not in versions:
                versions.append(reading.model_version)
            if reading.truncated:
                truncated.append(page)
            job.done += 1

        if not texts:
            job.state = "cancelled" if stopped == "cancelled" else "failed"
            job.message = "" if stopped == "cancelled" else stopped
            return

        text = "\n\n".join(f"[page {n}]\n{t}" for n, t in texts) if is_pdf else texts[0][1]
        notes = []
        if engine.external:
            notes.append("Machine reading by a vision model, not verified against the image.")
        if len(texts) < job.total:
            notes.append(f"Incomplete: {len(texts)} of {job.total} chosen pages were read.")
        if truncated:
            notes.append(f"Cut off by the model's length limit on page(s) {', '.join(map(str, truncated))}.")
        with writing():
            # the account or the source may have been deleted while the model was reading
            if (still_allowed is not None and not still_allowed()) or job.item_id not in repo.projection().items:
                job.state, job.message = "cancelled", "The source was deleted."
                return
            if room is not None and (refusal := room(len(text.encode("utf-8")))) is not None:
                job.state, job.message = "failed", refusal
                return
            job.rep_id = repo.create_representation(
                item_id=job.item_id,
                kind="transcription",
                producer=engine.producer,
                producer_version=", ".join(versions),
                text=text,
                parameters={"pages": [n for n, _ in texts], "hint": hint,
                            **({"template_sha256": hashlib.sha256(build_prompt(hint).encode("utf-8")).hexdigest()} if engine.external else {})},
                quality=Quality(notes=" ".join(notes)) if notes else None,
            )
        job.state = "done" if len(texts) == job.total else "partial"
        job.message = "" if stopped in ("", "cancelled") else stopped
