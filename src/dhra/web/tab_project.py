"""One project per browser tab: `/p/<project id>/anything` works in that project.

The cookie names one project for the whole browser, so two tabs cannot work in two
projects. A tab opened at `/p/<id>/` carries its project in the address instead.
Nothing is trusted from the address: the project id only *names* a project, and
membership and role are checked on every request exactly as for the cookie.

The layer strips the prefix before the application sees the request, passes the id in
an internal header (any header the client sent under that name is removed first), and
puts the prefix back on the local links, form targets and redirects the application
writes, so the tab stays in its project when you click around.
"""

from __future__ import annotations

import re
from typing import Any

HEADER = b"x-dhra-project"
_PREFIX = re.compile(r"^/p/([0-9a-f]{16})(/.*)?$")
# local, absolute targets only ("/x", not "//host"); "/static/.." is the same for every project and "/projects.." is the
# browser-wide project list and switch, which must leave the tab's project, not stay in it
_LOCAL = re.compile(r"""((?:href|action|src|formaction)\s*=\s*["'])/(?!/|static/|projects)""", re.I)
_REFRESH = re.compile(r"""(http-equiv=["']refresh["'][^>]*url=)/(?!/)""", re.I)


def project_of(headers: list[tuple[bytes, bytes]]) -> str:
    for name, value in headers:
        if name == HEADER:
            return value.decode("latin-1")
    return ""


def prefix_links(html: str, project_id: str) -> str:
    base = f"/p/{project_id}/"
    return _REFRESH.sub(lambda m: m.group(1) + base, _LOCAL.sub(lambda m: m.group(1) + base, html))


class TabProjectMiddleware:
    def __init__(self, app: Any) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = [(k, v) for k, v in scope["headers"] if k != HEADER]  # never from the client
        match = _PREFIX.match(scope["path"])
        if not match:
            return await self.app({**scope, "headers": headers}, receive, send)
        project_id, rest = match.group(1), match.group(2) or "/"
        inner = {**scope, "headers": [*headers, (HEADER, project_id.encode())], "path": rest}
        if "raw_path" in scope and scope["raw_path"]:
            inner["raw_path"] = rest.encode()
        held: dict[str, Any] = {}
        chunks: list[bytes] = []

        async def wrapped(message: dict) -> None:
            if message["type"] == "http.response.start":
                head = [(k, v) for k, v in message.get("headers", [])]
                kind = next((v.decode("latin-1") for k, v in head if k == b"content-type"), "")
                head = [(k, (f"/p/{project_id}".encode() + v) if k == b"location" and v.startswith(b"/") and not v.startswith(b"//") else v)
                        for k, v in head]
                if kind.startswith("text/html"):
                    held["start"] = {**message, "headers": head}  # sent with the body, once its length is known
                else:
                    await send({**message, "headers": head})
            elif message["type"] == "http.response.body" and "start" in held:
                chunks.append(message.get("body", b""))
                if not message.get("more_body"):
                    body = prefix_links(b"".join(chunks).decode("utf-8", errors="replace"), project_id).encode("utf-8")
                    head = [(k, v) for k, v in held["start"]["headers"] if k != b"content-length"]
                    head.append((b"content-length", str(len(body)).encode()))
                    await send({**held["start"], "headers": head})
                    await send({"type": "http.response.body", "body": body})
            else:
                await send(message)

        await self.app(inner, receive, wrapped)
