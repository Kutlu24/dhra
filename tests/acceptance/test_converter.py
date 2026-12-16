"""The document converter service: OCR and PDF reading in a separate container. Real poppler and Tesseract, local only."""

import io
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
import requests

from dhra import converter, converter_service, local_programs
from dhra.ocr import OCRError, pdf_page_count, render_pdf_page, tesseract_languages
from dhra.transcribe import ExtractionTooLarge, PdfToTextTranscriber, TesseractTranscriber, text_budget

pytestmark = pytest.mark.skipif(not (shutil.which("pdftotext") and shutil.which("tesseract")), reason="needs poppler and tesseract")

TOKEN = "t" * 32
MARK = "ZEBRAMARKER1849"


def make_pdf(pages: list[str]) -> bytes:
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(len(pages)))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>".encode())
    for i, text in enumerate(pages):
        content = f"BT /F1 24 Tf 72 700 Td ({text}) Tj ET".encode()
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {4 + 2 * i} 0 R "
                    f"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>".encode())
        objs.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for n, body in enumerate(objs, 1):
        offsets.append(out.tell())
        out.write(f"{n} 0 obj\n".encode() + body + b"\nendobj\n")
    xref = out.tell()
    out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
    for off in offsets:
        out.write(f"{off:010d} 00000 n \n".encode())
    out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return out.getvalue()


def make_png(text: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont
    image = Image.new("L", (900, 160), 255)
    ImageDraw.Draw(image).text((20, 30), text, fill=0, font=ImageFont.load_default(size=80))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


PDF = make_pdf([f"First page {MARK}", "Second page text"])


@pytest.fixture(scope="module")
def service():
    env = {**os.environ, "PORT": "0", "HOST": "127.0.0.1", "DHRA_CONVERTER_TOKEN": TOKEN}
    proc = subprocess.Popen([sys.executable, "-m", "dhra.converter_service"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline()
    assert line.startswith("listening on "), line
    yield {"url": f"http://127.0.0.1:{int(line.split()[-1])}", "proc": proc}
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture
def remote(service, monkeypatch):
    monkeypatch.setenv("DHRA_CONVERTER_URL", service["url"])
    monkeypatch.setenv("DHRA_CONVERTER_TOKEN", TOKEN)
    return service["url"]


def test_the_service_refuses_to_start_without_a_token():
    with pytest.raises(SystemExit):
        converter_service.make_server("127.0.0.1", 0, "")


def test_only_health_is_open_and_a_wrong_token_is_refused(service):
    assert requests.get(service["url"] + "/health").status_code == 200
    for headers in ({}, {"X-Converter-Token": "wrong"}):
        assert requests.get(service["url"] + "/languages", headers=headers).status_code == 401
        assert requests.post(service["url"] + "/pdf/text", data=PDF, headers=headers).status_code == 401


def test_a_pdf_gives_the_same_text_remotely_and_locally(remote, monkeypatch):
    remote_result = PdfToTextTranscriber().transcribe(PDF)
    monkeypatch.delenv("DHRA_CONVERTER_URL")
    local_result = PdfToTextTranscriber().transcribe(PDF)
    assert MARK in remote_result.text and remote_result.text == local_result.text
    assert remote_result.producer == "pdftotext" and remote_result.producer_version == local_result.producer_version


def test_page_count_and_page_image_work_through_the_converter(remote):
    assert pdf_page_count(PDF) == 2
    assert render_pdf_page(PDF, 1).startswith(b"\x89PNG")


def test_ocr_reads_an_image_and_reports_confidence(remote):
    result = TesseractTranscriber(lang="eng").transcribe(make_png("ZEBRA 1849"))
    assert "ZEBRA" in result.text and result.producer == "tesseract" and result.producer_version
    assert result.quality.mean_char_confidence is not None and "per-word" in result.quality.notes


def test_languages_come_from_the_converter(remote):
    assert "eng" in tesseract_languages() and tesseract_languages() == local_programs.tesseract_languages()


def test_the_application_side_needs_none_of_the_programs_when_a_converter_is_set(remote, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))  # no pdftotext, no tesseract, no poppler in this process
    assert shutil.which("pdftotext") is None
    assert MARK in PdfToTextTranscriber().transcribe(PDF).text
    assert pdf_page_count(PDF) == 2 and "eng" in tesseract_languages()
    assert "ZEBRA" in TesseractTranscriber(lang="eng").transcribe(make_png("ZEBRA 1849")).text


def test_the_installations_own_text_quota_is_still_applied_to_what_comes_back(remote):
    def refuse(size):
        raise ExtractionTooLarge("over this installation's quota")

    with text_budget(refuse), pytest.raises(ExtractionTooLarge):
        PdfToTextTranscriber().transcribe(PDF)


def test_bad_input_is_refused_with_the_same_exception_types(remote):
    with pytest.raises(ValueError):
        TesseractTranscriber(lang="eng").transcribe(b"not an image at all")  # refused on this side, before sending
    with pytest.raises(converter.ConverterError):
        converter.ocr(make_png("x"), "xx_notinstalled")
    with pytest.raises(OCRError, match="PDF"):  # a PDF that is not one: the same error as when read locally
        pdf_page_count(b"this is not a pdf")


def test_nothing_of_a_document_is_written_to_the_services_log(service, remote):
    PdfToTextTranscriber().transcribe(PDF)
    converter.ocr(make_png("ZEBRA 1849"), "eng")
    service["proc"].terminate()
    log = service["proc"].stderr.read()
    service["proc"].wait(timeout=10)
    assert "POST /pdf/text" in log and MARK not in log and "ZEBRA" not in log


def test_an_unreachable_converter_is_a_plain_error_and_languages_are_just_empty(monkeypatch):
    monkeypatch.setenv("DHRA_CONVERTER_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("DHRA_CONVERTER_TOKEN", TOKEN)
    assert tesseract_languages() == []
    with pytest.raises(converter.ConverterError, match="did not answer"):
        converter.pdf_pages(PDF)
    with pytest.raises(OSError):
        PdfToTextTranscriber().transcribe(PDF)


# --- limits, in a server run inside the test so that a slow job can be held ----------------------------------------


@pytest.fixture
def inner(monkeypatch):
    server = converter_service.make_server("127.0.0.1", 0, TOKEN)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("DHRA_CONVERTER_URL", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setenv("DHRA_CONVERTER_TOKEN", TOKEN)
    yield server
    server.shutdown()


def test_a_body_over_the_limit_is_refused(inner, monkeypatch):
    monkeypatch.setattr(converter_service, "MAX_BYTES", 50)
    with pytest.raises(converter.ConverterError, match="413"):
        converter.pdf_pages(PDF)


def test_a_second_document_is_answered_busy_while_the_only_slot_is_taken(inner, monkeypatch):
    monkeypatch.setattr(converter_service, "JOBS", threading.BoundedSemaphore(1))
    started, release = threading.Event(), threading.Event()

    def slow(data):
        started.set()
        release.wait(10)
        return 3

    monkeypatch.setattr(local_programs, "pdf_page_count", slow)
    first = []
    t = threading.Thread(target=lambda: first.append(converter.pdf_pages(PDF)))
    t.start()
    assert started.wait(5)
    with pytest.raises(converter.ConverterError, match="busy"):
        converter.pdf_pages(PDF)
    release.set()
    t.join(10)
    assert first == [3]


def test_a_program_that_runs_too_long_comes_back_as_the_usual_timeout(inner, monkeypatch):
    def hang(self, data):
        raise subprocess.TimeoutExpired("pdftotext", 120)

    monkeypatch.setattr(PdfToTextTranscriber, "transcribe", hang)
    monkeypatch.setattr(converter_service, "PdfToTextTranscriber", PdfToTextTranscriber)
    with pytest.raises(subprocess.TimeoutExpired):
        converter.pdf_text(PDF)


# --- the converter is not trusted with the application's memory: its answers are bounded and checked ------------------


@pytest.fixture
def liar(monkeypatch):
    """A converter that answers whatever the test says, to see what the application does with a bad answer."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    answer = {"status": 200, "type": "application/json", "body": b"{}", "chunks": None, "headers": {}}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _reply(self):
            if self.command == "POST":
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(answer["status"])
            self.send_header("Content-Type", answer["type"])
            for name, value in answer["headers"].items():
                self.send_header(name, value)
            if answer["chunks"] is None:
                self.send_header("Content-Length", str(len(answer["body"])))
            self.end_headers()
            try:
                if answer["chunks"] is None:
                    self.wfile.write(answer["body"])
                else:
                    for chunk in answer["chunks"]():
                        self.wfile.write(chunk)
            except OSError:
                pass  # the client hung up, as it should when the answer is too big

        do_GET = do_POST = _reply

    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("DHRA_CONVERTER_URL", f"http://127.0.0.1:{server.server_address[1]}")
    monkeypatch.setenv("DHRA_CONVERTER_TOKEN", TOKEN)
    yield answer
    server.shutdown()


def _text_answer(liar, text=b"hello", **headers):
    liar["type"], liar["body"] = "text/plain; charset=utf-8", text
    liar["headers"] = {"X-Producer": "pdftotext", "X-Producer-Version": "v1", **headers}


def test_a_text_answer_without_its_metadata_or_with_bad_metadata_is_refused(liar):
    _text_answer(liar)
    assert converter.pdf_text(PDF) == {"text": "hello", "producer": "pdftotext", "producer_version": "v1"}
    for headers in ({"X-Producer": ""}, {"X-Producer-Version": "v" * 600}):
        _text_answer(liar, **headers)
        with pytest.raises(converter.ConverterError, match="unreadable"):
            converter.pdf_text(PDF)
    _text_answer(liar, text=b"\xff\xfe not utf-8")
    with pytest.raises(converter.ConverterError, match="unreadable"):
        converter.pdf_text(PDF)
    for confidence in ("7", "nan", "-1", "abc"):
        _text_answer(liar, **{"X-Mean-Confidence": confidence, "X-Producer": "tesseract"})
        with pytest.raises(converter.ConverterError, match="unreadable"):
            converter.ocr(make_png("x"), "eng")
    _text_answer(liar, **{"X-Mean-Confidence": "0.5", "X-Notes": "per-word%20confidence"})
    assert converter.ocr(make_png("x"), "eng")["notes"] == "per-word confidence"


def test_small_answers_are_checked_for_kind_size_and_depth(liar):
    import json
    liar["body"] = json.dumps({"pages": "many"}).encode()
    with pytest.raises(converter.ConverterError):
        converter.pdf_pages(PDF)
    liar["body"] = b'{"languages": "eng"}'
    assert converter.languages() == []
    liar["body"] = b'{"pages": 3, "padding": "' + b"x" * 100_000 + b'"}'  # a small answer has a small limit
    with pytest.raises(converter.ConverterError, match="too large"):
        converter.pdf_pages(PDF)
    liar["body"] = b"[" * 20_000 + b"]" * 20_000  # nesting that would exhaust the parser's stack
    with pytest.raises(converter.ConverterError, match="unreadable"):
        converter.pdf_pages(PDF)
    assert converter.languages() == []


def test_the_text_limit_is_the_applications_own_text_limit():
    from dhra.transcribe import MAX_EXTRACTED_BYTES
    assert converter.MAX_TEXT_BYTES == MAX_EXTRACTED_BYTES


def test_an_answer_that_is_too_big_is_cut_off_and_never_held_whole(liar, monkeypatch):
    monkeypatch.setattr(converter, "MAX_TEXT_BYTES", 1000)
    _text_answer(liar, text=b"a" * 5000)  # announced length is over the limit
    with pytest.raises(converter.ConverterError, match="too large"):
        converter.pdf_text(PDF)
    read = []

    def endless():
        for _ in range(100_000):  # no Content-Length: only reading it all would show how long it goes on
            read.append(1)
            yield b"x" * 1000

    liar["chunks"] = endless
    with pytest.raises(converter.ConverterError, match="too large"):
        converter.pdf_text(PDF)
    assert len(read) < 200  # stopped soon after the limit, not after 100 MB


def test_a_page_image_over_its_limit_is_refused(liar, monkeypatch):
    monkeypatch.setattr(converter, "MAX_PAGE_BYTES", 1000)
    liar["type"], liar["body"] = "image/png", b"\x89PNG\r\n\x1a\n" + b"0" * 5000
    with pytest.raises(converter.ConverterError, match="too large"):
        converter.render_page(PDF, 1)
    liar["body"] = b"not a png at all"
    with pytest.raises(converter.ConverterError, match="unreadable"):
        converter.render_page(PDF, 1)


def test_a_pdf_upload_while_the_converter_is_down_says_so_and_saves_nothing(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from dhra.repo import DHRARepo
    from dhra.web.app import build_app

    monkeypatch.setenv("DHRA_CONVERTER_URL", "http://127.0.0.1:9")  # nothing listens here
    monkeypatch.setenv("DHRA_CONVERTER_TOKEN", "t" * 20)
    repo = DHRARepo(tmp_path / "store")
    page = TestClient(build_app(repo)).post("/ingest", data={"source_id": "s", "access_basis": "public_domain"},
                                            files={"file": ("a.pdf", b"%PDF-1.4\n%%EOF", "application/pdf")})
    assert page.status_code == 503
    assert "converter is not answering" in page.text
    assert not repo.projection().active_item_ids()
