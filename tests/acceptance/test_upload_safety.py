"""Uploaded files are hostile input: what reaches a parser, and what comes out."""

from __future__ import annotations

import io
import shutil

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from dhra.repo import DHRARepo
from dhra.transcribe import require_image
from dhra.web.app import build_app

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
