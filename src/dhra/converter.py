"""Client of the document converter service (`dhra.converter_service`).

OCR and PDF reading need Tesseract and poppler, and the libraries they pull in make up about half of the known
vulnerabilities of the application image. With `DHRA_CONVERTER_URL` set, the application image carries none of them:
it sends the document to the converter, a separate container with no other job and no network of its own, and gets text
(or a page image) back. Without it, everything runs on this machine as before (`dhra.local_programs`).

`DHRA_CONVERTER_TOKEN` (or `DHRA_CONVERTER_TOKEN_FILE`) is the shared secret both sides hold. Failures are raised as the
same exception types the local programs raise (a timeout stays `subprocess.TimeoutExpired`, an oversized result
`ExtractionTooLarge`, a refused input `ValueError`), so that callers need no special case. A converter that does not
answer is a `ConverterError`, an `OSError`.
"""

from __future__ import annotations

import json
import os
import subprocess

CLIENT_TIMEOUT = 150  # seconds; the converter stops a program after 120
# what an answer may weigh. The converter reads untrusted documents, so a converter that has been taken over must not be
# able to fill this application's memory: an answer is read in pieces and dropped as soon as it passes its limit.
MAX_JSON_BYTES = 128 * 1024 * 1024  # text up to 20 MB, as escaped JSON, with room to spare
MAX_PAGE_BYTES = 64 * 1024 * 1024  # a page image scaled to a long edge of 2576 pixels is far smaller


class ConverterError(OSError):
    """The converter did not answer, was busy, or refused the request. Never contains document text."""


def enabled() -> bool:
    return bool(os.environ.get("DHRA_CONVERTER_URL", "").strip())


def _token() -> str:
    path = os.environ.get("DHRA_CONVERTER_TOKEN_FILE", "").strip()
    if path:
        try:
            return open(path, encoding="utf-8").read().strip()
        except OSError:
            return ""
    return os.environ.get("DHRA_CONVERTER_TOKEN", "").strip()


def _raise_for(status: int, body: bytes) -> None:
    if status < 400:
        return
    try:
        parsed = json.loads(body[:65536])
    except ValueError:
        parsed = {}
    parsed = parsed if isinstance(parsed, dict) else {}
    code, message = str(parsed.get("code", "")), str(parsed.get("error", ""))[:200]
    if code == "timeout":
        raise subprocess.TimeoutExpired("converter", 120)
    if code == "too_large":
        from dhra.transcribe import ExtractionTooLarge
        raise ExtractionTooLarge(message or "this file holds too much text")
    if code == "failed":
        raise subprocess.CalledProcessError(1, "converter")
    if code == "program_error":
        from dhra.local_programs import ProgramError
        raise ProgramError(message or "This PDF could not be read.")
    if code == "bad_input":
        raise ValueError(message or "this file is not readable")
    if status == 503:
        raise ConverterError("The document converter is busy; try again in a moment.")
    raise ConverterError(f"The document converter refused the request ({status}).")


def _call(method: str, path: str, data: bytes | None = None, params: dict | None = None, *, limit: int | None = None) -> bytes:
    import requests  # not at the top: the converter service itself imports this module and needs no HTTP client

    limit = MAX_JSON_BYTES if limit is None else limit
    base = os.environ.get("DHRA_CONVERTER_URL", "").strip().rstrip("/")
    too_large = ConverterError("The document converter's answer is too large.")
    try:
        with requests.request(method, base + path, data=data, params=params, timeout=CLIENT_TIMEOUT, allow_redirects=False, stream=True,
                              headers={"X-Converter-Token": _token(), "Content-Type": "application/octet-stream"}) as response:
            announced = response.headers.get("Content-Length", "")
            if announced.isdigit() and int(announced) > limit:
                raise too_large
            body = bytearray()
            for piece in response.iter_content(65536):
                body += piece
                if len(body) > limit:
                    raise too_large  # leaving the block closes the connection; nothing more is read
            status = response.status_code
    except requests.RequestException as exc:
        raise ConverterError("The document converter did not answer.") from exc
    _raise_for(status, bytes(body))
    return bytes(body)


def _fields(body: bytes, **kinds: tuple) -> dict:
    """The answer as a dict that has every named field with a value of the named type(s); anything else is refused."""
    unreadable = ConverterError("The document converter gave an unreadable answer.")
    try:
        parsed = json.loads(body)
    except ValueError as exc:
        raise unreadable from exc
    if not isinstance(parsed, dict):
        raise unreadable
    for name, accepted in kinds.items():
        value = parsed.get(name)
        if isinstance(value, bool) or not isinstance(value, accepted):
            raise unreadable
    return parsed


def languages() -> list[str]:
    try:
        found = _fields(_call("GET", "/languages"), languages=(list,))["languages"]
    except ConverterError:
        return []  # like a missing Tesseract: nothing to offer
    return sorted(x for x in found if isinstance(x, str) and len(x) < 40)


def pdf_text(data: bytes) -> dict:
    """{"text", "producer", "producer_version"}"""
    got = _fields(_call("POST", "/pdf/text", data), text=(str,), producer=(str,), producer_version=(str,))
    return {k: got[k] for k in ("text", "producer", "producer_version")}


def pdf_pages(data: bytes) -> int:
    pages = _fields(_call("POST", "/pdf/info", data), pages=(int,))["pages"]
    if not 1 <= pages <= 1_000_000:
        raise ConverterError("The document converter gave an unreadable answer.")
    return pages


def render_page(data: bytes, page: int) -> bytes:
    image = _call("POST", "/pdf/page", data, {"n": int(page)}, limit=MAX_PAGE_BYTES)
    if not image.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ConverterError("The document converter gave an unreadable answer.")
    return image


def ocr(data: bytes, lang: str) -> dict:
    """{"text", "producer", "producer_version", "mean_char_confidence", "notes"}"""
    body = _call("POST", "/ocr", data, {"lang": lang})
    got = _fields(body, text=(str,), producer=(str,), producer_version=(str,))
    parsed = json.loads(body)
    confidence, notes = parsed.get("mean_char_confidence"), parsed.get("notes")
    if confidence is not None and (isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1):
        raise ConverterError("The document converter gave an unreadable answer.")
    if notes is not None and (not isinstance(notes, str) or len(notes) > 2000):
        raise ConverterError("The document converter gave an unreadable answer.")
    return {**{k: got[k] for k in ("text", "producer", "producer_version")}, "mean_char_confidence": confidence, "notes": notes}
