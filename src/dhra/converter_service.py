"""The document converter: reads PDFs and page images with poppler and Tesseract, for the application.

Runs as its own container (`Dockerfile.converter`) on a network the outside cannot reach, holds no accounts, no keys and
no store, and keeps nothing: a document arrives in a request, is read under the same confinement as before
(`dhra.sandbox`, resource ceilings, a time limit) and the text goes back in the answer. Nothing is written to a log
but method, path and status.

    POST /pdf/text   body: PDF            -> the text (UTF-8); X-Producer, X-Producer-Version
    POST /pdf/info   body: PDF            -> {"pages"}
    POST /pdf/page   body: PDF, ?n=       -> PNG
    POST /ocr        body: image, ?lang=  -> the text (UTF-8); X-Producer, X-Producer-Version, X-Mean-Confidence, X-Notes
    GET  /languages                       -> {"languages": [...]}
    GET  /health

Every request but /health carries `X-Converter-Token`, the secret both sides hold (DHRA_CONVERTER_TOKEN or
DHRA_CONVERTER_TOKEN_FILE). Without a token the service refuses to start. At most DHRA_CONVERTER_JOBS (default 2) documents are
read at once; another one is answered with 503. A body larger than DHRA_CONVERTER_MAX_BYTES (default 128 MB) is refused.
Errors are answered as {"error", "code"} with no document text.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit

from dhra import local_programs
from dhra.transcribe import ExtractionTooLarge, PdfToTextTranscriber, TesseractTranscriber

MAX_BYTES = int(os.environ.get("DHRA_CONVERTER_MAX_BYTES", str(128 * 1024 * 1024)))
JOBS = threading.BoundedSemaphore(max(1, int(os.environ.get("DHRA_CONVERTER_JOBS", "2"))))
_LANG = re.compile(r"[A-Za-z_]+(?:\+[A-Za-z_]+){0,7}")


def _token() -> str:
    path = os.environ.get("DHRA_CONVERTER_TOKEN_FILE", "").strip()
    if path:
        return open(path, encoding="utf-8").read().strip()
    return os.environ.get("DHRA_CONVERTER_TOKEN", "").strip()


class _Refused(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


class Handler(BaseHTTPRequestHandler):
    server_version = "dhra-converter"
    protocol_version = "HTTP/1.1"
    token = ""

    def log_message(self, format: str, *args: object) -> None:  # method, path and status only; never a body
        sys.stderr.write(f"{self.command} {urlsplit(self.path).path} {args[1] if len(args) > 1 else ''}\n")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _text(self, text: str, producer: str, version: str, confidence: float | None = None, notes: str | None = None) -> None:
        """The text as the body, so that the application needs no JSON parse of something as large as a document."""
        safe = " ._-:()/,;+"  # a header value is ASCII; the application unquotes it
        headers = {"X-Producer": quote(producer, safe=safe), "X-Producer-Version": quote(version, safe=safe)}
        if confidence is not None:
            headers["X-Mean-Confidence"] = repr(float(confidence))
        if notes:
            headers["X-Notes"] = quote(notes, safe=safe)
        body = text.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for name, value in headers.items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data).encode("utf-8"), "application/json")

    def _authorised(self) -> bool:
        return bool(self.token) and hmac.compare_digest(self.headers.get("X-Converter-Token", "").encode(), self.token.encode())

    def _body(self) -> bytes:
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            raise _Refused(411, "bad_request", "A body with a length is required.") from None
        if size < 0:
            raise _Refused(400, "bad_request", "Bad length.")
        if size > MAX_BYTES:
            raise _Refused(413, "too_big", "The document is too large.")
        data = self.rfile.read(size)
        if len(data) != size:
            raise _Refused(400, "bad_request", "The body was cut short.")
        return data

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/health":
            return self._json(200, {"ok": True})
        if not self._authorised():
            return self._json(401, {"error": "not authorised", "code": "unauthorised"})
        if path == "/languages":
            return self._json(200, {"languages": local_programs.tesseract_languages()})
        self._json(404, {"error": "not found", "code": "not_found"})

    def do_POST(self) -> None:
        parts = urlsplit(self.path)
        if not self._authorised():
            self.close_connection = True  # the body is not read for someone who may not send one
            return self._json(401, {"error": "not authorised", "code": "unauthorised"})
        if not JOBS.acquire(blocking=False):
            self.close_connection = True
            return self._json(503, {"error": "busy", "code": "busy"})
        try:
            data = self._body()
            query = parse_qs(parts.query)
            self._route(parts.path, data, query)
        except _Refused as exc:
            self.close_connection = True
            self._json(exc.status, {"error": exc.message, "code": exc.code})
        except subprocess.TimeoutExpired:
            self._json(504, {"error": "the program took too long", "code": "timeout"})
        except ExtractionTooLarge:
            self._json(413, {"error": "this file holds too much text", "code": "too_large"})
        except ValueError as exc:  # an input that is not a readable image or PDF
            self._json(400, {"error": str(exc)[:200], "code": "bad_input"})
        except local_programs.ProgramError as exc:
            self._json(422, {"error": str(exc)[:200], "code": "program_error"})
        except (OSError, subprocess.SubprocessError):
            self._json(502, {"error": "the program failed", "code": "failed"})
        finally:
            JOBS.release()

    def _route(self, path: str, data: bytes, query: dict[str, list[str]]) -> None:
        if path == "/pdf/text":
            result = PdfToTextTranscriber().transcribe(data)
            return self._text(result.text, result.producer, result.producer_version)
        if path == "/pdf/info":
            return self._json(200, {"pages": local_programs.pdf_page_count(data)})
        if path == "/pdf/page":
            try:
                number = int(query.get("n", [""])[0])
            except ValueError:
                raise _Refused(400, "bad_request", "A page number is required.") from None
            if not 1 <= number <= 100_000:
                raise _Refused(400, "bad_request", "Bad page number.")
            return self._send(200, local_programs.render_pdf_page(data, number), "image/png")
        if path == "/ocr":
            lang = query.get("lang", ["eng"])[0]
            installed = local_programs.tesseract_languages()
            if not _LANG.fullmatch(lang) or not installed or any(part not in installed for part in lang.split("+")):
                raise _Refused(400, "bad_request", "That language is not installed.")
            result = TesseractTranscriber(lang=lang).transcribe(data)
            quality = result.quality
            return self._text(result.text, result.producer, result.producer_version,
                              quality.mean_char_confidence if quality else None, quality.notes if quality else None)
        self._json(404, {"error": "not found", "code": "not_found"})


def make_server(host: str, port: int, token: str) -> ThreadingHTTPServer:
    if not token:
        raise SystemExit("DHRA_CONVERTER_TOKEN (or DHRA_CONVERTER_TOKEN_FILE) must be set: the converter does not run open.")
    handler = type("BoundHandler", (Handler,), {"token": token})
    server = ThreadingHTTPServer((host, port), handler)
    server.daemon_threads = True
    return server


def main() -> None:
    server = make_server(os.environ.get("HOST", "0.0.0.0"), int(os.environ.get("PORT", "8081")), _token())
    print(f"listening on {server.server_address[1]}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
