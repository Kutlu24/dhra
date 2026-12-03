"""Every page of a multi-page image counts against the OCR limits."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from dhra import transcribe


def _pages(fmt: str, *sizes: tuple[int, int]) -> bytes:
    frames = [Image.new("L", size, 20 * number) for number, size in enumerate(sizes)]
    out = io.BytesIO()
    frames[0].save(out, fmt, save_all=True, append_images=frames[1:])
    return out.getvalue()


@pytest.fixture(autouse=True)
def small_limits(monkeypatch):
    monkeypatch.setattr(transcribe, "MAX_OCR_PIXELS", 10_000)
    monkeypatch.setattr(transcribe, "MAX_OCR_TOTAL_PIXELS", 25_000)
    monkeypatch.setattr(transcribe, "MAX_OCR_FRAMES", 5)


def test_an_ordinary_multi_page_tiff_is_accepted_whole():
    data = _pages("TIFF", (100, 80), (100, 80), (100, 80))
    transcribe.require_image(data)  # and the original bytes, with all pages, are what the engine gets


@pytest.mark.parametrize("data", [
    pytest.param(_pages("TIFF", (10, 10), (200, 200)), id="large-second-tiff-page"),
    pytest.param(_pages("TIFF", *[(100, 90)] * 4), id="too-many-pixels-in-total"),
    pytest.param(_pages("TIFF", *[(10, 10)] * 6), id="too-many-tiff-pages"),
    pytest.param(_pages("GIF", *[(10, 10)] * 6), id="too-many-gif-frames"),
    pytest.param(_pages("GIF", *[(100, 90)] * 4), id="large-gif-animation"),
])
def test_limits_cover_every_page(data):
    with pytest.raises(ValueError, match="too large"):
        transcribe.require_image(data)
