"""Uploaded files are hostile input: what reaches a parser, and what comes out."""

from __future__ import annotations

import io
import shutil
import zipfile
import zlib

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from dhra import transcribe
from dhra.accounts import AccountStore
from dhra.repo import DHRARepo
from dhra.transcribe import require_image
from dhra.web.app import build_app
from dhra.web.limits import Limits
from dhra.web.security import SecurityConfig

needs_tesseract = pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract is not installed")


def _picture(fmt: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(out, fmt)
    return out.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "TIFF", "GIF", "BMP", "WEBP"])
def test_real_images_are_accepted(fmt):
    require_image(_picture(fmt))


@pytest.mark.parametrize("data", [b"/etc/hostname\n", b"relative/page.png\n", b"BM/not/an/image\n", b"P5\n/etc/passwd\n", b""])
def test_anything_but_an_image_is_refused(data):
    with pytest.raises(ValueError):
        require_image(data)


@needs_tesseract
def test_an_uploaded_file_list_cannot_make_the_server_read_its_own_files(tmp_path):
    secret = tmp_path / "outside_the_store.png"
    image = Image.new("RGB", (900, 160), "white")
    ImageDraw.Draw(image).text((20, 40), "CANARY SECRET WORD", fill="black", font=ImageFont.load_default(size=64))
    image.save(secret)
    repo = DHRARepo(tmp_path / "store")
    client = TestClient(build_app(repo), follow_redirects=False)

    response = client.post("/ingest", data={"source_id": "s"},
                           files={"file": ("page.png", f"{secret}\n".encode(), "image/png")})

    assert response.status_code == 400
    assert not repo.projection().items

    with pytest.raises(ValueError):
        repo.ingest_image(f"{secret}\n".encode(), source_id="s")  # the command line and every importer end here


# -- text hidden in documents ------------------------------------------------

needs_pdftotext = pytest.mark.skipif(not shutil.which("pdftotext"), reason="pdftotext is not installed")


def _expanding_pdf(pages: int = 200, lines: int = 100) -> bytes:
    """A small file whose compressed page, used many times over, yields megabytes of text."""
    content = b"BT /F1 6 Tf 20 780 Td " + b"(" .join([b""] + [b"abcd " * 20 + b") Tj 0 -7 Td "] * lines) + b"ET"
    packed = zlib.compress(content, 9)
    objects = [b"<</Type/Catalog/Pages 2 0 R>>", b"", b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
               b"<</Length %d/Filter/FlateDecode>>stream\n" % len(packed) + packed + b"\nendstream"]
    kids = []
    for _ in range(pages):
        objects.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 600 800]/Resources<</Font<</F1 3 0 R>>>>/Contents 4 0 R>>")
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<</Type/Pages/Count %d/Kids[%s]>>" % (pages, b" ".join(kids))
    out, offsets = io.BytesIO(), []
    out.write(b"%PDF-1.4\n")
    for number, body in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")
    table = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    out.write(b"".join(b"%010d 00000 n \n" % offset for offset in offsets))
    out.write(b"trailer\n<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, table))
    return out.getvalue()


def _member(tmp_path, **limits):
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "acc", session_secret="s" * 32,
                    security=SecurityConfig(require_auth=True), mailer=None, sign_in_providers={},
                    limits=Limits(free_disk_mb=0, **limits))
    client = TestClient(app, follow_redirects=False)
    assert client.post("/signup", data={"username": "u1", "password": "password-123", "password_confirm": "password-123"}).status_code == 303
    store = AccountStore(tmp_path / "acc")
    return client, DHRARepo(store.user_store_path(store.accounts()[0].user_id))


@needs_pdftotext
@pytest.mark.parametrize("name,route", [("x.pdf", "/ingest"), ("x.zip", "/import/zip")])
def test_text_inside_a_pdf_counts_against_the_text_limit(tmp_path, name, route):
    pdf = _expanding_pdf()
    assert len(pdf) < 100_000
    data = pdf
    if name.endswith(".zip"):
        packed = io.BytesIO()
        with zipfile.ZipFile(packed, "w") as archive:
            archive.writestr("a.pdf", pdf)
        data = packed.getvalue()
    client, repo = _member(tmp_path, text_mb=1)

    response = client.post(route, data={"source_id": "s"}, files={"file": (name, data)})

    assert response.status_code in (200, 400, 413)
    assert not repo.projection().items
    assert repo.events.path.stat().st_size < 100_000


def test_text_inside_an_xml_file_counts_against_the_text_limit(tmp_path):
    xml = b"<TEI><text>" + b"word " * 300_000 + b"</text></TEI>"
    client, repo = _member(tmp_path, text_mb=1)
    assert client.post("/ingest", data={"source_id": "s"}, files={"file": ("x.xml", xml)}).status_code == 413
    assert not repo.projection().items


@needs_pdftotext
def test_a_document_cannot_pass_the_hard_cap_even_without_quotas(tmp_path, monkeypatch):
    monkeypatch.setattr(transcribe, "MAX_EXTRACTED_BYTES", 200_000)
    repo = DHRARepo(tmp_path / "s")
    with pytest.raises(transcribe.ExtractionTooLarge):
        repo.ingest_pdf(_expanding_pdf(), source_id="s")
    assert not repo.projection().items


def test_parsers_do_not_inherit_the_applications_secrets(monkeypatch):
    monkeypatch.setenv("DHRA_SESSION_SECRET", "x" * 40)
    monkeypatch.setenv("GPUSTACK_API_KEY", "k")
    assert not {"DHRA_SESSION_SECRET", "GPUSTACK_API_KEY"} & set(transcribe.parser_env())
