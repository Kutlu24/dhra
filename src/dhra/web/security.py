"""Request-level security: one pure-ASGI middleware plus small helpers.

Pure ASGI (not BaseHTTPMiddleware) on purpose: it must also see WebSocket
connections (the mounted /interpreter app) and it enforces body limits while
the body streams in, not after it is already in memory.

Defaults are safe for the public Render demo (nothing here locks it out);
the stricter, internal-deployment behaviour is opt-in via environment:

  DHRA_REQUIRE_AUTH=1       every page except /login needs a valid session
  DHRA_SIGNUP=closed        no self-service sign-up (use `dhra user-add`)
  DHRA_MAX_UPLOAD_MB=25     request-body cap (interpreter: 10 MB)
  DHRA_ALLOWED_ORIGINS=...  extra origins allowed to POST (comma-separated)
  DHRA_TRUST_PROXY=1        believe X-Forwarded-For/-Host/-Proto (only behind
                            a reverse proxy you control)
  DHRA_COOKIE_SECURE=1|0    force the session cookie's Secure flag (default:
                            on whenever the request arrived over https)
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import threading
import time
from collections import OrderedDict, deque
from dataclasses import dataclass, replace
from http.cookies import SimpleCookie
from typing import Any, Callable
from urllib.parse import urlsplit

from fastapi.exceptions import HTTPException

log = logging.getLogger("dhra.security")

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
_PUBLIC_PATHS = frozenset({"/healthz", "/login", "/logout", "/signup", "/robots.txt", "/privacy", "/terms"})
_PUBLIC_PREFIXES = ("/static/", "/lang/", "/signup/", "/password/", "/auth/")
# Apple answers a sign-in with a POST from its own site. That one path accepts it; the handler requires the signed
# state cookie set when this browser started the sign-in.
_CROSS_SITE_POSTS = {"/auth/apple/callback": "https://appleid.apple.com"}


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    return default if raw is None else raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class SecurityConfig:
    max_upload_bytes: int = 25 * 1024 * 1024
    interpreter_max_bytes: int = 10 * 1024 * 1024
    require_auth: bool = False
    signup_closed: bool = False
    allowed_origins: frozenset[str] = frozenset()
    trust_proxy: bool = False
    proxy_hops: int = 1  # trusted proxies in front; X-Forwarded-For is read this many entries from the right
    cookie_secure: bool | None = None  # None = decide per request
    allowed_hosts: frozenset[str] = frozenset()  # empty = any; set for a server that only answers on this computer

    def local_only(self) -> "SecurityConfig":
        """Without login, a web page could point its own name at 127.0.0.1
        (DNS rebinding) and then read and write as if it were this app. So
        only the local names, and those of DHRA_ALLOWED_ORIGINS, are served."""
        if self.require_auth:
            return self
        named = {urlsplit(o).hostname for o in self.allowed_origins}
        return replace(self, allowed_hosts=frozenset({"127.0.0.1", "localhost", "::1", *filter(None, named)}))

    @classmethod
    def from_env(cls) -> "SecurityConfig":
        try:
            max_mb = float(os.environ.get("DHRA_MAX_UPLOAD_MB", "25"))
        except ValueError:
            max_mb = 25.0
        secure_raw = os.environ.get("DHRA_COOKIE_SECURE")
        origins = {o.strip().rstrip("/").lower() for o in os.environ.get("DHRA_ALLOWED_ORIGINS", "").split(",") if o.strip()}
        return cls(
            max_upload_bytes=max(1, int(max_mb * 1024 * 1024)),
            require_auth=_env_bool("DHRA_REQUIRE_AUTH"),
            signup_closed=os.environ.get("DHRA_SIGNUP", "open").strip().lower() == "closed",
            allowed_origins=frozenset(origins),
            trust_proxy=_env_bool("DHRA_TRUST_PROXY"),
            proxy_hops=_env_hops(),
            cookie_secure=None if secure_raw is None else _env_bool("DHRA_COOKIE_SECURE"),
        )


def _env_hops() -> int:
    try:
        return max(1, int(os.environ.get("DHRA_PROXY_HOPS", "1")))
    except ValueError:
        return 1


def _bucket(addr: str) -> str:
    """Rate-limit bucket for an address: IPv6 clients usually control a whole
    /64, so counting single addresses would hand one attacker unlimited
    fresh keys. IPv4 (and anything unparseable) is used as is."""
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return addr
    if ip.version == 6:
        # Addresses that merely embed an IPv4 client are that client, not
        # a shared /64 (otherwise unrelated users would share one bucket).
        if ip.ipv4_mapped is not None:
            return str(ip.ipv4_mapped)
        if ip.sixtofour is not None:
            return str(ip.sixtofour)
        if ip.teredo is not None:
            return str(ip.teredo[1])
        return str(ipaddress.ip_network(f"{ip}/64", strict=False).network_address) + "/64"
    return addr


def client_ip(headers: dict[str, str], client: Any, trust_proxy: bool, hops: int = 1) -> str:
    """Peer address. With a trusted proxy, X-Forwarded-For is read from the
    RIGHT: each proxy appends the address it saw, so the entries the client
    itself wrote sit on the left and are spoofable; the entry `hops` from the
    right is the first one a trusted proxy vouches for. Without a trusted
    proxy the header is ignored entirely."""
    if trust_proxy:
        parts = [p.strip() for p in headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if parts:
            return _bucket(parts[-min(hops, len(parts))])
    return _bucket(client[0]) if client else "unknown"


def is_https(headers: dict[str, str], scheme: str, trust_proxy: bool) -> bool:
    if scheme in ("https", "wss"):
        return True
    return trust_proxy and headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https"


class AttemptLimiter:
    """Sliding-window attempt counter, in-process (like the rest of this
    app's state: single process; with several workers each has its own).

    Fixed memory, O(1) per call, and the bound must hurt neither side:
      - keys that reached `max_attempts` live in their own table
        (`_throttled`) and are never evicted to make room;
      - every other key is in `_active`, an LRU: when the table is full the
        least recently used one is dropped in O(1) (after one rate-limited
        sweep of expired windows);
      - if the table is full of throttled keys, nothing can be evicted, so
        new keys are counted together in one shared overflow window. That
        window is itself limited: once it fills, unseen keys are blocked
        (fail closed, but only during an actual flood of throttled keys).
    Spraying fresh keys is also bounded from outside: each costs the sender
    a failed attempt, and the per-address limiter caps those."""

    MAX_KEYS = 50_000
    SWEEP_INTERVAL = 5.0

    def __init__(self, max_attempts: int, window_seconds: float, clock: Callable[[], float] = time.monotonic, max_keys: int | None = None):
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._clock = clock
        self._max_keys = max_keys or self.MAX_KEYS
        self._overflow_max = max(100, 20 * max_attempts)
        self._active: OrderedDict[str, deque[float]] = OrderedDict()
        self._throttled: dict[str, deque[float]] = {}
        self._overflow: deque[float] = deque()
        self._last_sweep = float("-inf")
        self._lock = threading.Lock()

    def _trim(self, hits: deque[float]) -> None:
        cutoff = self._clock() - self.window
        while hits and hits[0] < cutoff:
            hits.popleft()

    def _current(self, key: str) -> deque[float] | None:
        """The key's live window (trimmed), moving it between tables as its
        count crosses the threshold; None if unseen or fully expired."""
        hits = self._throttled.get(key)
        table = self._throttled
        if hits is None:
            hits = self._active.get(key)
            table = self._active
        if hits is None:
            return None
        self._trim(hits)
        if not hits:
            del table[key]
            return None
        if table is self._throttled and len(hits) < self.max_attempts:
            del self._throttled[key]
            self._active[key] = hits
        elif table is self._active and len(hits) >= self.max_attempts:
            del self._active[key]
            self._throttled[key] = hits
        return hits

    def _sweep(self) -> None:
        now = self._clock()
        if now - self._last_sweep < self.SWEEP_INTERVAL:
            return
        self._last_sweep = now
        for k in [*self._active, *self._throttled]:
            self._current(k)

    def _overflow_blocked(self) -> bool:
        self._trim(self._overflow)
        return len(self._overflow) >= self._overflow_max

    def blocked(self, key: str) -> bool:
        with self._lock:
            hits = self._current(key)
            if hits is None:
                return self._overflow_blocked()  # unseen key: only blocked during a flood
            return len(hits) >= self.max_attempts

    def record(self, key: str) -> None:
        with self._lock:
            hits = self._current(key)
            if hits is None:
                if len(self._active) + len(self._throttled) >= self._max_keys:
                    self._sweep()
                if len(self._active) + len(self._throttled) >= self._max_keys:
                    if not self._active:  # full of throttled keys: nothing evictable
                        self._trim(self._overflow)
                        self._overflow.append(self._clock())
                        return
                    self._active.popitem(last=False)  # LRU, O(1)
                hits = self._active.setdefault(key, deque())
            hits.append(self._clock())
            if key in self._active:
                self._active.move_to_end(key)
                if len(hits) >= self.max_attempts:
                    del self._active[key]
                    self._throttled[key] = hits

    def reset(self, key: str) -> None:
        with self._lock:
            self._active.pop(key, None)
            self._throttled.pop(key, None)

    def retry_after(self, key: str) -> int:
        with self._lock:
            hits = self._current(key)
            if hits is None:
                self._trim(self._overflow)
                if self._overflow_blocked():
                    return max(1, int(self._overflow[0] + self.window - self._clock()) + 1)
                return 0
            if len(hits) < self.max_attempts:
                return 0
            return max(1, int(hits[0] + self.window - self._clock()) + 1)


def _human(n: int) -> str:
    return f"{n // (1024 * 1024)} MB" if n >= 1024 * 1024 else f"{max(1, n // 1024)} KB"


class _TooLarge(HTTPException):
    """An HTTPException on purpose: FastAPI turns any other exception raised
    while it reads the body into a generic 400, but re-raises HTTPException,
    so the client gets the accurate 413."""

    def __init__(self) -> None:
        super().__init__(status_code=413, detail="Request body too large.")


def _has_too_large(exc: BaseException) -> bool:
    if isinstance(exc, _TooLarge):
        return True
    return any(_has_too_large(e) for e in getattr(exc, "exceptions", ()))


class SecurityMiddleware:
    def __init__(self, app: Any, config: SecurityConfig, is_authenticated: Callable[[dict[str, str]], bool] | None = None):
        self.app = app
        self.config = config
        self.is_authenticated = is_authenticated

    # -- helpers ---------------------------------------------------------

    def _origin_ok(self, headers: dict[str, str], scheme: str = "http") -> bool:
        """Validate the browser's source origin against this request's target.

        Fetch Metadata rejects cross-site requests even when Origin and Referer
        are absent. Requests without any browser origin signals still support
        command-line clients such as curl.
        """
        origin = headers.get("origin")
        if origin is None:
            referer = headers.get("referer")
            if not referer:
                return headers.get("sec-fetch-site", "").lower() != "cross-site"
            try:
                parts = urlsplit(referer)
            except ValueError:
                return False
            origin = f"{parts.scheme}://{parts.netloc}"
        origin = origin.rstrip("/").lower()
        if origin == "null":
            return False
        if origin in self.config.allowed_origins:
            return True
        # Fetch Metadata is supplied by browsers even when privacy settings
        # suppress Origin and Referer. Explicitly allowed origins above may
        # cross sites; every other cross-site command is refused.
        if headers.get("sec-fetch-site", "").lower() == "cross-site":
            return False
        try:
            parsed = urlsplit(origin)
        except ValueError:
            return False
        if parsed.scheme not in ("http", "https") or parsed.path or parsed.query or parsed.fragment:
            return False
        if parsed.scheme != scheme:
            return False
        netloc = parsed.netloc
        hosts = {headers.get("host", "").lower()}
        if self.config.trust_proxy and headers.get("x-forwarded-host"):
            hosts.add(headers["x-forwarded-host"].split(",")[0].strip().lower())
        return bool(netloc) and netloc in hosts

    @staticmethod
    def _public(path: str) -> bool:
        return path in _PUBLIC_PATHS or path.startswith(_PUBLIC_PREFIXES)

    async def _deny(self, scope: dict, send: Any, status: int, message: str, *, location: str | None = None) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 4401 if status == 401 else 1008})
            return
        headers = [(b"content-type", b"text/plain; charset=utf-8"), (b"content-length", str(len(message)).encode())]
        if location:
            headers.append((b"location", location.encode()))
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": message.encode()})

    # -- ASGI ------------------------------------------------------------

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        path = scope.get("path", "")
        is_ws = scope["type"] == "websocket"

        async def audit_send(message: dict) -> None:
            if message["type"] == "http.response.start" and message["status"] in (401, 403, 413, 421, 429):
                area = ("auth" if path.startswith(("/auth", "/login", "/password")) else
                        "credentials" if path.startswith("/connections") else
                        "model" if path.startswith(("/chat", "/assistant", "/ocr")) else
                        "speech" if path.startswith("/interpreter") else "other")
                # No URL, query string, account id, source text, token or client address.
                log.warning(json.dumps({"event": "request_denied", "area": area, "status": message["status"]}))
            await send(message)

        if self.config.allowed_hosts:
            try:
                host = urlsplit("//" + headers.get("host", "")).hostname
            except ValueError:
                host = None
            if host not in self.config.allowed_hosts:
                await self._deny(scope, audit_send, 421, "Unknown host name.")
                return
        method = scope.get("method", "GET")

        expected_cross_site = method == "POST" and path in _CROSS_SITE_POSTS and headers.get("origin") == _CROSS_SITE_POSTS[path]
        transport_scheme = scope.get("scheme", "http")
        scheme = {"ws": "http", "wss": "https"}.get(transport_scheme, transport_scheme)
        if self.config.trust_proxy and headers.get("x-forwarded-proto", "").split(",")[0].strip().lower() == "https":
            scheme = "https"
        if (is_ws or method not in _SAFE_METHODS) and not expected_cross_site and not self._origin_ok(headers, scheme):
            await self._deny(scope, audit_send, 403, "Cross-origin request refused.")
            return

        if self.config.require_auth and not self._public(path):
            if self.is_authenticated is None or not self.is_authenticated(headers):
                if not is_ws and method in ("GET", "HEAD"):
                    await self._deny(scope, audit_send, 303, "Login required.", location="/login")
                else:
                    await self._deny(scope, audit_send, 401, "Login required.")
                return

        if is_ws or method in _SAFE_METHODS:
            await self.app(scope, receive, audit_send)
            return

        limit = self.config.interpreter_max_bytes if path.startswith("/interpreter") else self.config.max_upload_bytes
        declared = headers.get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            await self._deny(scope, audit_send, 413, f"Request body too large (limit {_human(limit)}).")
            return

        received = 0
        started = False
        exceeded = False
        sent_413 = False
        too_large = f"Request body too large (limit {_human(limit)})."

        async def counting_receive() -> dict:
            nonlocal received, exceeded
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    exceeded = True
                    raise _TooLarge
            return message

        async def tracking_send(message: dict) -> None:
            nonlocal started, sent_413
            if exceeded:
                # Whatever the app made of the aborted read (FastAPI wraps it
                # in a generic 400), the client gets the accurate 413.
                if not sent_413:
                    sent_413 = True
                    await self._deny(scope, audit_send, 413, too_large)
                return
            if message["type"] == "http.response.start":
                started = True
            await audit_send(message)

        try:
            await self.app(scope, counting_receive, tracking_send)
        except BaseException as exc:  # noqa: BLE001 - re-raised unless it is our own size abort
            if not _has_too_large(exc):
                raise
            if not started and not sent_413:
                await self._deny(scope, audit_send, 413, too_large)


def user_cookie_value(headers: dict[str, str], cookie_name: str) -> str | None:
    raw = headers.get("cookie")
    if not raw:
        return None
    jar: SimpleCookie = SimpleCookie()
    try:
        jar.load(raw)
    except Exception:  # noqa: BLE001 - malformed Cookie header is just "no cookie"
        return None
    morsel = jar.get(cookie_name)
    return morsel.value if morsel else None
