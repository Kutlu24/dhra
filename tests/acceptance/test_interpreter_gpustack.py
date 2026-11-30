"""Interpreter backend order with a GPUStack gateway -- offline, no real calls."""

from __future__ import annotations

import httpx
import pytest
from openai import APIConnectionError

from dhra.interpreter import gpustack, speech, translate
from dhra.interpreter.config import settings


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    values = dict(
        gpustack_base_url="https://gpu.example/v1", gpustack_api_key="k", groq_api_key="g", glm_api_key="z",
        gemini_api_key=None, anthropic_api_key=None, translate_provider="auto", stt_provider="auto",
    )
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(gpustack, "_unreachable_until", 0.0)


@pytest.fixture
def calls(monkeypatch):
    """Records which backend was asked; names in `failing` raise."""
    seen: list[str] = []
    failing: set[str] = set()

    def fake(name):
        def run(*args):
            seen.append(name)
            if name in failing:
                raise RuntimeError("down")
            return name

        return run

    for name in ("gpustack", "glm", "groq"):
        monkeypatch.setattr(translate, f"_call_{name}", fake(name))
    for name in ("gpustack", "groq", "local"):
        monkeypatch.setattr(speech, f"_transcribe_{name}", fake(name))
    return seen, failing


def test_gpustack_is_tried_first(calls):
    assert translate.translate("merhaba", "de") == "gpustack"
    assert speech.transcribe(b"x", "a.webm", "tr") == "gpustack"


def test_failure_falls_back_to_groq_first(calls):
    seen, failing = calls
    failing.add("gpustack")
    assert translate.translate("merhaba", "de") == "groq"
    assert speech.transcribe(b"x", "a.webm", "tr") == "groq"
    assert seen == ["gpustack", "groq", "gpustack", "groq"]


def test_unconfigured_keeps_the_old_order(calls, monkeypatch):
    seen, _ = calls
    monkeypatch.setattr(settings, "gpustack_api_key", None)
    assert translate.translate("merhaba", "de") == "groq"
    assert speech.transcribe(b"x", "a.webm", "tr") == "groq"
    assert "gpustack" not in seen


def test_gpustack_speech_mode_never_sends_audio_to_groq(calls, monkeypatch):
    seen, failing = calls
    failing.add("gpustack")
    monkeypatch.setattr(settings, "stt_provider", "gpustack")
    assert speech.transcribe(b"x", "a.webm", "tr") == "local"
    assert seen == ["gpustack", "local"]


def test_unreachable_gateway_is_skipped_for_a_while(monkeypatch):
    def unreachable(client):
        raise APIConnectionError(request=httpx.Request("POST", "https://gpu.example/v1"))

    assert gpustack.available()
    with pytest.raises(APIConnectionError):
        gpustack.call(unreachable, timeout=1.0)
    assert not gpustack.available()
    monkeypatch.setattr(gpustack, "_unreachable_until", 0.0)  # the cooldown has passed
    assert gpustack.available()
