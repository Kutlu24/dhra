"""The public demo shows the example corpus and changes nothing.

Decision of the owner, 2026-12-03: visitors of the open, login-less demo may
look around; uploading, changing and anything that makes the server ask an
outside service is off.
"""

from __future__ import annotations

import os

NOTICE = ("This is a read-only demo with invented example data. Uploading, changing and outside services are "
          "switched off. For your own workspace, install DHRA.")
_SAFE = frozenset({"GET", "HEAD", "OPTIONS"})
_NO_ROUTES = ("/compliance", "/auth")  # asked with GET, but they reach outside


def read_only(require_auth: bool, environ: dict[str, str] | None = None) -> bool:
    """DHRA_READ_ONLY=1 switches it on, =0 off. Unset: on for a deployment on
    Render without required login, which is the public demo."""
    env = os.environ if environ is None else environ
    choice = (env.get("DHRA_READ_ONLY") or "").strip()
    if choice:
        return choice != "0"
    return bool(env.get("RENDER")) and not require_auth


class ReadOnlyMiddleware:
    """Plain ASGI, so that it covers the mounted interpreter and its sockets."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] == "http":
            path = scope.get("path", "")
            outside = any(path == p or path.startswith(p + "/") for p in _NO_ROUTES)
            if scope.get("method") not in _SAFE or outside:
                body = NOTICE.encode()
                await send({"type": "http.response.start", "status": 403, "headers": [
                    (b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
