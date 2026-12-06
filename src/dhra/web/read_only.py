"""The public demo preserves its example corpus while allowing opted-in rooms.

Decision of the owner, 2026-12-03: visitors of the open, login-less demo may
look around without changing research data. The interpreter is separately
enabled for the public demo by the owner, 2026-12-06.
"""

from __future__ import annotations

import os
import re

NOTICE = ("This is a read-only demo for research with invented example data. Uploading and changing research data "
          "are switched off. For your own workspace, install DHRA.")
_SAFE = frozenset({"GET", "HEAD", "OPTIONS"})
_NO_ROUTES = ("/compliance", "/auth")  # asked with GET, but they reach outside
_INTERPRETER_WRITE = re.compile(r"^/interpreter/rooms(?:/[^/]+/speak)?/?$")


def read_only(require_auth: bool, environ: dict[str, str] | None = None) -> bool:
    """DHRA_READ_ONLY=1 switches it on, =0 off. Unset: on for a deployment on
    Render without required login, which is the public demo."""
    env = os.environ if environ is None else environ
    choice = (env.get("DHRA_READ_ONLY") or "").strip()
    if choice:
        return choice != "0"
    return bool(env.get("RENDER")) and not require_auth


def demo_interpreter_enabled(require_auth: bool, environ: dict[str, str] | None = None) -> bool:
    """The Render demo permits ephemeral interpreter rooms, unless switched off."""
    env = os.environ if environ is None else environ
    if not read_only(require_auth, env):
        return False
    choice = env.get("DHRA_DEMO_INTERPRETER")
    return (choice.strip().lower() in {"1", "true", "yes", "on"}) if choice is not None else bool(env.get("RENDER"))


class ReadOnlyMiddleware:
    """Plain ASGI, so that it covers the mounted interpreter and its sockets."""

    def __init__(self, app, interpreter_enabled: bool = False):
        self.app = app
        self.interpreter_enabled = interpreter_enabled

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            if self.interpreter_enabled and scope.get("path", "").startswith("/interpreter/ws/"):
                await self.app(scope, receive, send)
                return
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] == "http":
            path = scope.get("path", "")
            outside = any(path == p or path.startswith(p + "/") for p in _NO_ROUTES)
            interpreter_write = (self.interpreter_enabled and scope.get("method") == "POST"
                                 and _INTERPRETER_WRITE.fullmatch(path))
            if (scope.get("method") not in _SAFE and not interpreter_write) or outside:
                body = NOTICE.encode()
                await send({"type": "http.response.start", "status": 403, "headers": [
                    (b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
