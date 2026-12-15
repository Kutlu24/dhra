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

import os
import subprocess

CLIENT_TIMEOUT = 150  # seconds; the converter stops a program after 120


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


def _raise_for(response) -> None:
    if response.status_code < 400:
        return
    try:
        body = response.json()
    except ValueError:
        body = {}
    code, message = body.get("code", ""), str(body.get("error", ""))[:200]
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
    if response.status_code == 503:
        raise ConverterError("The document converter is busy; try again in a moment.")
    raise ConverterError(f"The document converter refused the request ({response.status_code}).")


def _call(method: str, path: str, data: bytes | None = None, params: dict | None = None):
    import requests  # not at the top: the converter service itself imports this module and needs no HTTP client

    base = os.environ.get("DHRA_CONVERTER_URL", "").strip().rstrip("/")
    try:
        response = requests.request(method, base + path, data=data, params=params, timeout=CLIENT_TIMEOUT, allow_redirects=False,
                                    headers={"X-Converter-Token": _token(), "Content-Type": "application/octet-stream"})
    except requests.RequestException as exc:
        raise ConverterError("The document converter did not answer.") from exc
    _raise_for(response)
    return response


def _json(response) -> dict:
    try:
        body = response.json()
    except ValueError as exc:
        raise ConverterError("The document converter gave an unreadable answer.") from exc
    if not isinstance(body, dict):
        raise ConverterError("The document converter gave an unreadable answer.")
    return body


def languages() -> list[str]:
    try:
        found = _json(_call("GET", "/languages")).get("languages", [])
    except ConverterError:
        return []  # like a missing Tesseract: nothing to offer
    return sorted(str(x) for x in found if isinstance(x, str))


def pdf_text(data: bytes) -> dict:
    """{"text", "producer", "producer_version"}"""
    return _json(_call("POST", "/pdf/text", data))


def pdf_pages(data: bytes) -> int:
    pages = _json(_call("POST", "/pdf/info", data)).get("pages")
    if not isinstance(pages, int) or pages < 1:
        raise ConverterError("The document converter gave an unreadable answer.")
    return pages


def render_page(data: bytes, page: int) -> bytes:
    return _call("POST", "/pdf/page", data, {"n": int(page)}).content


def ocr(data: bytes, lang: str) -> dict:
    """{"text", "producer", "producer_version", "mean_char_confidence", "notes"}"""
    return _json(_call("POST", "/ocr", data, {"lang": lang}))
