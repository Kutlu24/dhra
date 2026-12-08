"""Speech-to-text and text-to-speech, both free/keyless:

- STT: faster-whisper - runs the open-source Whisper model locally (CPU),
  no API key, no per-use cost. First call downloads the model weights to
  a local cache (~500MB for "small", see config.WHISPER_MODEL_SIZE).
- TTS: edge-tts - wraps Microsoft Edge's free text-to-speech web service.
  No account/key needed, but it does call out over the network (not a
  local model) - if that service is ever unreachable, TTS degrades; STT
  still works fully offline.

Both replaced an earlier OpenAI-based version - see README for why.
"""
from __future__ import annotations

import asyncio
import io
import logging
import tempfile
import threading
from pathlib import Path

import edge_tts
from faster_whisper import WhisperModel
from faster_whisper.audio import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

from . import gpustack
from .config import settings


class SpeechError(Exception):
    """A real backend failure (bad audio, model load error, edge-tts
    network failure). Callers are expected to catch this and degrade
    (e.g. skip the TTS button, or show "transcription failed" for one
    utterance) rather than crash the room for every participant."""


_model: WhisperModel | None = None

# Whisper inference is what actually pushed a free-tier 512MB instance over
# its memory limit in production (confirmed via Render's own OOM event, not
# a guess) when two transcriptions landed at the same time - each inference
# allocates its own activation buffers on top of the model weights already
# in memory. Serializing to one inference at a time keeps peak memory
# bounded to "one utterance's worth" regardless of how many participants
# talk in quick succession; the cost is a queued participant waits a couple
# of extra seconds rather than the whole process crashing.
_transcribe_semaphore = threading.Semaphore(1)


def _get_model() -> WhisperModel:
    # Loaded once per process, not per request - construction loads the
    # model weights into memory, which is the slow part.
    global _model
    if _model is None:
        _model = WhisperModel(
            settings.whisper_model_size,
            device="cpu",
            compute_type="int8",
            cpu_threads=settings.whisper_cpu_threads,
        )
    return _model


def _transcribe_groq(audio_bytes: bytes, filename: str, language_hint: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=settings.groq_api_key, base_url="https://api.groq.com/openai/v1", timeout=30.0, max_retries=1)
    kwargs = {"language": language_hint} if language_hint else {}
    result = client.audio.transcriptions.create(
        file=(filename or "utterance.webm", audio_bytes), model=settings.groq_stt_model, temperature=0.0, **kwargs
    )
    return (result.text or "").strip()


def _transcribe_gpustack(audio_bytes: bytes, filename: str, language_hint: str) -> str:
    # Whisper can invent short subtitle-like phrases from silence or music.
    # Check for actual speech before spending a gateway request on each
    # automatically cut recording segment.
    samples = decode_audio(io.BytesIO(audio_bytes))
    if not get_speech_timestamps(
        samples,
        VadOptions(threshold=0.35, min_speech_duration_ms=120,
                   min_silence_duration_ms=150, speech_pad_ms=100),
    ):
        return ""
    kwargs = {"language": language_hint} if language_hint else {}
    result = gpustack.call(
        lambda client: client.audio.transcriptions.create(
            file=(filename or "utterance.webm", audio_bytes), model=settings.gpustack_stt_model, temperature=0.0, **kwargs
        ),
        timeout=30.0,
    )
    return (result.text or "").strip()


class Transcript(str):
    """The recognised text, which also says who recognised it."""

    provider: str = ""

    def __new__(cls, text: str, provider: str = "") -> "Transcript":
        made = super().__new__(cls, text)
        made.provider = provider
        return made


def transcribe(audio_bytes: bytes, filename: str, language_hint: str = "") -> str:
    if settings.stt_provider in ("auto", "gpustack") and gpustack.available():
        try:
            return Transcript(_transcribe_gpustack(audio_bytes, filename, language_hint), "gpustack")
        except Exception as exc:  # noqa: BLE001 - provider failures follow the configured mode
            logging.warning(f"GPUSTACK transcription failed ({type(exc).__name__}, status={getattr(exc, 'status_code', None)})")
            if settings.stt_provider == "gpustack":
                raise SpeechError("GPUStack transcription failed.") from exc
    if settings.stt_provider == "gpustack":
        raise SpeechError("GPUStack transcription is unavailable.")
    # with a university gateway configured, audio goes to another company only if the operator allows it
    guarded = settings.stt_provider == "auto" and gpustack.configured() and not settings.interpreter_external_fallback
    if settings.stt_provider in ("auto", "groq") and settings.groq_api_key and not guarded:
        try:
            return Transcript(_transcribe_groq(audio_bytes, filename, language_hint), "groq")
        except Exception as exc:  # noqa: BLE001 - degrade to the local model, same as translate's fallback chain
            logging.warning(f"GROQ transcription failed ({type(exc).__name__}, status={getattr(exc, 'status_code', None)}), using local Whisper")
    return Transcript(_transcribe_local(audio_bytes, filename, language_hint), "local")


def _transcribe_local(audio_bytes: bytes, filename: str, language_hint: str = "") -> str:
    """language_hint is the speaker's declared room language (ISO-639-1,
    e.g. "tr") - passed through as a hint, not a hard constraint: it
    measurably improves accuracy/latency when known, but Whisper still
    auto-detects fine without it."""
    suffix = Path(filename).suffix or ".webm"
    try:
        with _transcribe_semaphore, tempfile.NamedTemporaryFile(suffix=suffix) as f:
            f.write(audio_bytes)
            f.flush()
            # vad_filter=True: the press-and-hold interaction (README) means
            # every clip carries a beat of dead air at the start (time
            # between pressing the button and starting to speak) and the
            # end (time between finishing and releasing) - faster-whisper
            # bundles a Silero VAD filter that trims non-speech audio
            # before transcription, for free (no extra dependency, no API
            # call). Verified against real short clips with leading/
            # trailing silence: transcription still succeeds and drops the
            # silent padding instead of feeding it to the model.
            # beam_size=1 (greedy) and a single temperature pass: the
            # library's defaults (beam_size=5, best_of=5, and up to 6
            # temperature-fallback retries when a decode looks uncertain)
            # are tuned for offline batch-transcription accuracy, not a
            # live conversation - here they cost several extra seconds per
            # utterance for a marginal accuracy gain, which matters far
            # less in a live back-and-forth than the speaker waiting
            # several extra seconds for each turn.
            segments, _info = _get_model().transcribe(
                f.name,
                language=language_hint or None,
                vad_filter=True,
                beam_size=1,
                best_of=1,
                temperature=0.0,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
    except Exception as exc:  # noqa: BLE001
        raise SpeechError(str(exc)) from exc


# One representative neural voice per language - edge-tts offers several
# per language, this is just a reasonable default for each, not meant to
# be exhaustive (see `edge-tts --list-voices` for the full catalogue).
_VOICE_FOR_LANGUAGE = {
    "en": "en-US-AriaNeural",
    "de": "de-DE-KatjaNeural",
    "fr": "fr-FR-DeniseNeural",
    "it": "it-IT-ElsaNeural",
    "es": "es-ES-ElviraNeural",
    "ar": "ar-EG-SalmaNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
    "tr": "tr-TR-EmelNeural",
}


def synthesize(text: str, language_code: str = "") -> bytes:
    if not settings.tts_enabled:
        raise SpeechError("Reading aloud is switched off on this installation.")
    voice = _VOICE_FOR_LANGUAGE.get(language_code, "en-US-AriaNeural")
    try:
        return asyncio.run(_synthesize_async(text, voice))
    except Exception as exc:  # noqa: BLE001
        raise SpeechError(str(exc)) from exc


async def _synthesize_async(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text, voice)
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)
