"""Interpreter backend order with a GPUStack gateway -- offline, no real calls."""

from __future__ import annotations

import io
import wave

import pytest
from httpx import Request
from openai import APIConnectionError

from dhra.interpreter import gpustack, speech, translate
from dhra.interpreter.config import settings


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    values = dict(
        gpustack_base_url="https://gpu.example/v1", gpustack_api_key="k", groq_api_key="g", glm_api_key="z",
        gemini_api_key=None, anthropic_api_key=None, translate_provider="auto", stt_provider="auto",
        interpreter_external_fallback=False,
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


def test_gateway_failure_never_crosses_to_another_provider_by_default(calls):
    seen, failing = calls
    failing.add("gpustack")
    with pytest.raises(translate.TranslationError):
        translate.translate("merhaba", "de")
    assert speech.transcribe(b"x", "a.webm", "tr") == "local"
    assert seen == ["gpustack", "gpustack", "local"]


def test_chosen_provider_is_the_only_one_used(calls, monkeypatch):
    seen, failing = calls
    monkeypatch.setattr(settings, "translate_provider", "gpustack")
    monkeypatch.setattr(gpustack, "_unreachable_until", float("inf"))
    with pytest.raises(translate.TranslationError):
        translate.translate("merhaba", "de")
    assert seen == []


def test_failure_falls_back_to_groq_first(calls, monkeypatch):
    monkeypatch.setattr(settings, "interpreter_external_fallback", True)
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
    with pytest.raises(speech.SpeechError):
        speech.transcribe(b"x", "a.webm", "tr")
    assert seen == ["gpustack"]
    monkeypatch.setattr(gpustack, "_unreachable_until", float("inf"))
    with pytest.raises(speech.SpeechError):
        speech.transcribe(b"x", "a.webm", "tr")
    assert seen == ["gpustack"]


def test_unreachable_gateway_is_skipped_for_a_while(monkeypatch):
    def unreachable(client):
        raise APIConnectionError(request=Request("GET", "https://gpu.example/v1"))

    assert gpustack.available()
    with pytest.raises(APIConnectionError):
        gpustack.call(unreachable, timeout=1.0)
    assert not gpustack.available()
    monkeypatch.setattr(gpustack, "_unreachable_until", 0.0)  # the cooldown has passed
    assert gpustack.available()


def test_silent_segment_does_not_create_a_fake_gpu_transcript(monkeypatch):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(b"\x00\x00" * 16000)

    def gateway_should_not_be_called(*args, **kwargs):
        raise AssertionError("silent audio was sent to GPUStack")

    monkeypatch.setattr(gpustack, "call", gateway_should_not_be_called)
    assert speech._transcribe_gpustack(buffer.getvalue(), "silent.wav", "en") == ""
