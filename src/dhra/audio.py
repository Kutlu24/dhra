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

import tempfile
from collections.abc import Callable
from pathlib import Path

from dhra.models import Quality
from dhra.repo import DHRARepo
from dhra.transcribe import check_extracted

LANGUAGES = ("", "en", "de", "fr", "it", "tr", "ar", "es", "ru", "zh", "la")
MAX_DETAIL = 2000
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


def transcribe_local(data: bytes, language: str = "") -> tuple[Segments, str, str]:
    """(segments, producer, version) from the Whisper model on this server."""
    from importlib.metadata import version

    from dhra.interpreter import speech
    from dhra.interpreter.config import settings

    with speech._transcribe_semaphore, tempfile.TemporaryDirectory() as work:
        path = Path(work) / "recording"
        path.write_bytes(data)
        try:
            found, _info = speech._get_model().transcribe(str(path), language=language or None, vad_filter=True)
            segments = [(float(s.start), s.text) for s in found]
        except Exception as exc:  # noqa: BLE001 - whatever the decoder says, the researcher gets one plain message
            raise AudioError("The recording could not be transcribed.") from exc
    return segments, "faster-whisper", f"{version('faster-whisper')}/{settings.whisper_model_size}"


Transcriber = Callable[[bytes, str], tuple[Segments, str, str]]
