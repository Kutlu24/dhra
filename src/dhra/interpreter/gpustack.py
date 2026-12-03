"""Optional university-hosted GPUStack gateway (OpenAI-compatible) used for
both translation and speech-to-text. Off unless GPUSTACK_BASE_URL and
GPUSTACK_API_KEY are both set.

Such a gateway is typically reachable only inside the institution's
network. When it cannot be reached, it is skipped for a short while so a
live conversation does not wait for the same dead connection on every
utterance before falling back.
"""
from __future__ import annotations

import time
from collections.abc import Callable
from contextvars import ContextVar
from typing import TypeVar

# openai.Timeout, not `import httpx`: which HTTP library the openai package
# brings along differs between its versions.
from openai import APIConnectionError, OpenAI, Timeout

from .config import settings

CONNECT_TIMEOUT = 3.0
COOLDOWN_SECONDS = 60.0

_T = TypeVar("_T")
_unreachable_until = 0.0


# Set per request by the site that mounts the interpreter: False for people who
# may not use the institution's hardware. The gateway then does not exist for them.
permitted: ContextVar[bool] = ContextVar("gpustack_permitted", default=True)


def configured() -> bool:
    return permitted.get() and bool(settings.gpustack_base_url and settings.gpustack_api_key)


def available() -> bool:
    return configured() and time.monotonic() >= _unreachable_until


def call(request: Callable[[OpenAI], _T], *, timeout: float) -> _T:
    """Runs one request. No retry: the caller's fallback is the retry."""
    global _unreachable_until
    client = OpenAI(
        api_key=settings.gpustack_api_key,
        base_url=settings.gpustack_base_url,
        timeout=Timeout(timeout, connect=CONNECT_TIMEOUT),
        max_retries=0,
    )
    try:
        return request(client)
    except APIConnectionError:  # includes timeouts
        _unreachable_until = time.monotonic() + COOLDOWN_SECONDS
        raise
