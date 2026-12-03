"""Audio recordings as sources (Master M8). A recording of people is accepted
only with a declaration that consent was obtained (owner's decision,
2026-12-03); details are optional. It is transcribed on this server and goes
to no outside service. Withdrawal of consent is served by erasing the item
(dhra.erasure).

The transcript carries the time of each passage, so a locator into it also
says where in the recording to listen. It is a machine transcript until a
person has corrected it.
"""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from dhra import audio_worker
from dhra.models import Quality
from dhra.repo import DHRARepo
from dhra.transcribe import MAX_EXTRACTED_BYTES, check_extracted, limited, parser_env, read_output

log = logging.getLogger(__name__)

LANGUAGES = ("", "en", "de", "fr", "it", "tr", "ar", "es", "ru", "zh", "la")
MAX_DETAIL = 2000
MAX_SECONDS = 2 * 3600
WORKER_TIMEOUT = 3 * 3600
WORKER_CPU_SECONDS = 4 * 3600
WORKER_MEMORY_BYTES = 6 * 1024**3
Segments = list[tuple[float, str]]  # (start in seconds, text)


class AudioError(ValueError):
    pass


def media_type(data: bytes) -> str:
    """Told by the content, not by the file name."""
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav"
    if data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        return "audio/mpeg"
    if data[:4] == b"OggS":
        return "audio/ogg"
    if data[:4] == b"fLaC":
        return "audio/flac"
    if data[4:8] == b"ftyp":
        return "audio/mp4"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm"
    return ""


def add_recording(repo: DHRARepo, data: bytes, *, consent: bool, consent_detail: str = "", source_id: str = "recording",
                  reference: str = "", actor: str) -> str:
    """Keeps the recording; the transcript follows (add_transcript)."""
    if not consent:
        raise AudioError("A recording is only accepted with the declaration that consent was obtained.")
    detail = consent_detail.strip()
    if len(detail) > MAX_DETAIL or len(source_id) > 500 or len(reference) > 500:
        raise AudioError("One of the fields is too long.")
    kind = media_type(data)
    if not kind:
        raise AudioError("This file is not a recording DHRA knows (WAV, MP3, OGG, FLAC, M4A, WebM).")
    item_id = repo.acquire_item(data, source_id=source_id.strip() or "recording", method="manual_upload", access_basis="permission",
                                media_type=kind, redistributable=False, original_reference=reference.strip() or None)
    repo.events.append("consent.declared", item_id=item_id, detail=detail, actor=actor)
    return item_id


def consent(repo: DHRARepo, item_id: str) -> dict | None:
    return next((e for e in repo.events.read_all() if e["type"] == "consent.declared" and e["item_id"] == item_id), None)


def stamp(seconds: float) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}"


def add_transcript(repo: DHRARepo, item_id: str, segments: Segments, *, producer: str, version: str) -> str:
    if consent(repo, item_id) is None:  # erased, or never a recording
        raise AudioError("This recording is no longer there.")
    text = "\n".join(f"[{stamp(start)}] {words.strip()}" for start, words in segments if words.strip())
    check_extracted(text)
    return repo.create_representation(item_id=item_id, kind="transcription", producer=producer, producer_version=version, text=text,
                                      quality=Quality(notes="Machine transcript of a recording; times mark where each passage starts."))


def model_directory(size: str) -> str:
    """Where the Whisper model lies; fetched here, before the confined process, if it is not there yet."""
    if os.path.isdir(size):
        return size
    from faster_whisper.utils import download_model

    try:
        return download_model(size, local_files_only=True)
    except Exception:  # noqa: BLE001 - not cached yet
        return download_model(size)


def _python_paths() -> list[str]:
    """Where the interpreter's own code lies: libraries and DHRA, nothing else of what sys.path may name."""
    own = str(Path(__file__).resolve().parent.parent)
    libraries = [p for p in sys.path if os.path.isdir(p) and ("site-packages" in p or "dist-packages" in p)]
    return list(dict.fromkeys([own, *libraries]))


def worker_command(recording: Path, model: str, language: str, threads: int, out: Path) -> tuple[list[str], dict[str, str]]:
    # -P and -m: DHRA's own folder must not come first on the path, where calendar.py would hide the standard module
    command = [sys.executable, "-P", "-m", "dhra.audio_worker", str(recording), model, language,
               str(threads), str(MAX_SECONDS), str(out)]
    # a model cache keeps links in the model's folder and the files elsewhere: each target is named
    files = [str(entry.resolve()) for entry in Path(model).iterdir()] if os.path.isdir(model) else []
    readable = [*_python_paths(), sys.prefix, sys.base_prefix, str(Path(model).resolve()), *files]
    paths = _python_paths()
    environment = {**parser_env(), "PYTHONPATH": os.pathsep.join(paths), "HF_HUB_OFFLINE": "1", "PYTHONDONTWRITEBYTECODE": "1"}
    return (limited(command, read=tuple(dict.fromkeys(readable)), write=(str(recording.parent),), memory=WORKER_MEMORY_BYTES,
                    cpu=WORKER_CPU_SECONDS), environment)


def transcribe_local(data: bytes, language: str = "") -> tuple[Segments, str, str]:
    """(segments, producer, version) from the Whisper model on this server,
    run in a process of its own, confined and with ceilings."""
    from importlib.metadata import version

    from dhra.interpreter.config import settings

    if getattr(sys, "frozen", False):
        raise AudioError("Transcription is not available in the desktop package.")
    with tempfile.TemporaryDirectory() as work:
        recording, out = Path(work) / "recording", Path(work) / "segments.json"
        recording.write_bytes(data)
        try:
            command, environment = worker_command(recording, model_directory(settings.whisper_model_size), language,
                                                  settings.whisper_cpu_threads, out)
            done = subprocess.run(command, env=environment, cwd=work, capture_output=True, timeout=WORKER_TIMEOUT)
            if done.returncode == audio_worker.TOO_LONG:
                raise AudioError(f"The recording is longer than {MAX_SECONDS // 3600} hours; split it.")
            if done.returncode:
                log.warning("transcription worker ended with %s: %s", done.returncode, done.stderr[-2000:].decode(errors="replace"))
                raise AudioError("The recording could not be transcribed.")
            segments = [(float(start), str(words)) for start, words in json.loads(read_output(out, MAX_EXTRACTED_BYTES))]
        except AudioError:
            raise
        except Exception as exc:  # noqa: BLE001 - whatever went wrong, the researcher gets one plain message
            raise AudioError("The recording could not be transcribed.") from exc
    return segments, "faster-whisper", f"{version('faster-whisper')}/{settings.whisper_model_size}"


Transcriber = Callable[[bytes, str], tuple[Segments, str, str]]
