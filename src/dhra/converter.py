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
MAX_TEXT_BYTES = 20 * 1024 * 1024  # the application's own limit for the text of one source (dhra.transcribe.MAX_EXTRACTED_BYTES)
MAX_SMALL_BYTES = 64 * 1024  # {"pages"}, {"languages"} and every error answer
MAX_PAGE_BYTES = 64 * 1024 * 1024  # a page image scaled to a long edge of 2576 pixels is far smaller
MAX_HEADER_CHARS = 500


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
        parsed = json.loads(bytes(body[:MAX_SMALL_BYTES]))
    except (ValueError, RecursionError):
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


def _call(method: str, path: str, data: bytes | None = None, params: dict | None = None, *, limit: int = MAX_SMALL_BYTES):
    """(headers, body) of a successful answer; the body is read in pieces and refused once it passes `limit`."""
    import requests  # not at the top: the converter service itself imports this module and needs no HTTP client

    base = os.environ.get("DHRA_CONVERTER_URL", "").strip().rstrip("/")
    too_large = ConverterError("The document converter's answer is too large.")
    try:
        with requests.request(method, base + path, data=data, params=params, timeout=CLIENT_TIMEOUT, allow_redirects=False, stream=True,
                              headers={"X-Converter-Token": _token(), "Content-Type": "application/octet-stream"}) as response:
            announced = response.headers.get("Content-Length", "")
            failed = response.status_code >= 400
            cap = MAX_SMALL_BYTES if failed else limit  # an error answer is small whatever was asked
            if announced.isdigit() and int(announced) > cap:
                raise too_large
            body = bytearray()
            for piece in response.iter_content(65536):
                body += piece
                if len(body) > cap:
                    raise too_large  # leaving the block closes the connection; nothing more is read
            status, headers = response.status_code, dict(response.headers)
    except requests.RequestException as exc:
        raise ConverterError("The document converter did not answer.") from exc
    _raise_for(status, body)
    return headers, body


_UNREADABLE = "The document converter gave an unreadable answer."


def _small_json(body) -> dict:
    """One parse of a small answer; anything that is not a plain object, or is nested too deeply, is refused."""
    try:
        parsed = json.loads(bytes(body))
    except (ValueError, RecursionError) as exc:
        raise ConverterError(_UNREADABLE) from exc
    if not isinstance(parsed, dict):
        raise ConverterError(_UNREADABLE)
    return parsed


def _header(headers: dict, name: str, *, required: bool) -> str | None:
    from urllib.parse import unquote
    wanted = name.lower()
    value = next((v for k, v in headers.items() if k.lower() == wanted), None)
    if value is None or value == "":
        if required:
            raise ConverterError(_UNREADABLE)
        return None
    if len(value) > MAX_HEADER_CHARS:
        raise ConverterError(_UNREADABLE)
    return unquote(value)


def _text_answer(headers: dict, body) -> dict:
    try:
        text = body.decode("utf-8")  # strictly: bytes that are not text are refused, not repaired
    except UnicodeDecodeError as exc:
        raise ConverterError(_UNREADABLE) from exc
    return {"text": text, "producer": _header(headers, "X-Producer", required=True),
            "producer_version": _header(headers, "X-Producer-Version", required=True)}


def languages() -> list[str]:
    try:
        _headers, body = _call("GET", "/languages")
        found = _small_json(body).get("languages")
    except ConverterError:
        return []  # like a missing Tesseract: nothing to offer
    return sorted(x for x in found if isinstance(x, str) and len(x) < 40) if isinstance(found, list) else []


def pdf_text(data: bytes) -> dict:
    """{"text", "producer", "producer_version"}"""
    headers, body = _call("POST", "/pdf/text", data, limit=MAX_TEXT_BYTES)
    return _text_answer(headers, body)


def pdf_pages(data: bytes) -> int:
    _headers, body = _call("POST", "/pdf/info", data)
    pages = _small_json(body).get("pages")
    if isinstance(pages, bool) or not isinstance(pages, int) or not 1 <= pages <= 1_000_000:
        raise ConverterError(_UNREADABLE)
    return pages


def render_page(data: bytes, page: int) -> bytes:
    _headers, body = _call("POST", "/pdf/page", data, {"n": int(page)}, limit=MAX_PAGE_BYTES)
    if not body.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ConverterError(_UNREADABLE)
    return bytes(body)


def ocr(data: bytes, lang: str) -> dict:
    """{"text", "producer", "producer_version", "mean_char_confidence", "notes"}"""
    headers, body = _call("POST", "/ocr", data, {"lang": lang}, limit=MAX_TEXT_BYTES)
    answer = _text_answer(headers, body)
    raw = _header(headers, "X-Mean-Confidence", required=False)
    confidence = None
    if raw is not None:
        try:
            confidence = float(raw)
        except ValueError as exc:
            raise ConverterError(_UNREADABLE) from exc
        if not 0.0 <= confidence <= 1.0:  # also refuses nan
            raise ConverterError(_UNREADABLE)
    return {**answer, "mean_char_confidence": confidence, "notes": _header(headers, "X-Notes", required=False)}
