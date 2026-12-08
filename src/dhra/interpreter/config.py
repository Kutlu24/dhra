from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]

# The 9 languages requested for this project. Codes match what we pass to
# Whisper (ISO-639-1) and what GLM understands as plain language names -
# speech.py maps them separately to edge-tts's own voice-name format.
LANGUAGES: dict[str, str] = {
    "en": "English",
    "de": "German",
    "fr": "French",
    "it": "Italian",
    "es": "Spanish",
    "ar": "Arabic",
    "ru": "Russian",
    "zh": "Chinese",
    "tr": "Turkish",
}


class Settings(BaseSettings):
    # Speech-to-text: faster-whisper, runs locally (CPU), no API key, no
    # per-use cost - see speech.py/README for why this replaced OpenAI's
    # Whisper API. "small" is the minimum size that stays reasonably
    # accurate on non-Latin scripts (Arabic/Chinese/Russian) - "tiny"/"base"
    # degrade noticeably there even though they're faster. First use
    # downloads the model weights (~500MB for "small") to a local cache.
    whisper_model_size: str = "small"

    # ctranslate2 sizes its internal thread pool from the HOST's total
    # logical CPU count (std::thread::hardware_concurrency()), not from
    # any container CPU quota - if this process is running under a
    # Docker `cpus` limit smaller than the host's core count, leaving
    # this at 0 (auto) causes thread oversubscription against the CFS
    # quota, which is far slower than just "fewer cores" (real,
    # measured regression on the home-server deployment - see
    # home-server-infra/docs/DEPLOYMENT.md). Set to match that limit;
    # 0 keeps the old auto-detect behavior (fine on Render, which has
    # no such mismatch).
    whisper_cpu_threads: int = 0

    # Text translation only (cheap, text-in/text-out) - reuse GLM the same way
    # fundraising-assistant does: free-tier, and on a separate quota from
    # Gemini, so it doesn't compete with other projects' Gemini usage.
    # With interpreter_external_fallback off (default) a chosen provider is the only one used.
    translate_provider: str = "auto"  # "auto" | "gpustack" | "glm" | "gemini" | "groq" | "anthropic" (first tried; the rest are fallbacks)
    # Text and audio never move on to another provider on their own when a
    # provider was chosen (or the university gateway is configured), unless
    # the operator says so: INTERPRETER_EXTERNAL_FALLBACK=true.
    interpreter_external_fallback: bool = False
    # read-aloud uses Microsoft's online edge-tts service: TTS_ENABLED=false switches it off
    tts_enabled: bool = True
    glm_api_key: str | None = None
    glm_model: str = "glm-4.5-flash"
    glm_base_url: str = "http://omniroute:20129/v1/"  # OmniRoute (multi-provider gateway with fallback)
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    groq_api_key: str | None = None
    groq_model: str = "openai/gpt-oss-120b"
    # Speech-to-text backend: "auto" tries GPUStack (if configured), then
    # Groq's hosted Whisper when a Groq key is set (about a second per
    # utterance, vs ~40s for local Whisper on Render's free CPU), then the
    # local faster-whisper. "gpustack" uses only GPUStack; "local" forces
    # the local model even with keys present.
    stt_provider: str = "auto"  # "auto" | "gpustack" | "groq" | "local"
    groq_stt_model: str = "whisper-large-v3-turbo"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-haiku-4-5"
    # University-hosted GPUStack (OpenAI-compatible) for translation and
    # speech-to-text; used only when both URL and key are set. In "auto" it is
    # tried before the external providers above.
    gpustack_base_url: str = "https://gpustack.unibe.ch/v1"
    gpustack_api_key: str | None = None
    gpustack_model: str = "qwen3.8-27b"
    gpustack_stt_model: str = "faster-whisper-large-v3"

    # env_ignore_empty: compose passes ${VAR:-} as "", which means "not set",
    # not an invalid value that stops the whole server.
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"), extra="ignore", env_ignore_empty=True
    )


settings = Settings()
