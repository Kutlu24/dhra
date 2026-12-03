"""Signed session cookies for the accounts system.

Deliberately separate from `dhra.web.app`'s existing `LANGUAGE_COOKIE`
mechanism: that cookie carries a raw, unsigned 3-value language code,
safe only because `resolve_language()` allowlists against a tiny fixed
set. A session cookie carries a user id -- an unsigned value there would
let anyone set `dhra_session=<any-user-id>` and be logged in as them.
`itsdangerous` (the standard tool for exactly this in the
Flask/FastAPI/Starlette ecosystem -- Starlette's own SessionMiddleware
uses it) signs the cookie so tampering is detectable, not just discouraged.
"""

from __future__ import annotations

import os
import secrets
import time

from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

SESSION_COOKIE = "dhra_session"
SESSION_MAX_AGE = 60 * 60 * 24 * 30  # 30 days


def signing_keys(secret: str) -> list[str]:
    """For changing DHRA_SESSION_SECRET without signing everyone out: put the
    old value into DHRA_SESSION_SECRET_PREVIOUS until old cookies and links
    have expired (30 days). Not for a secret that leaked: drop that at once."""
    previous = os.environ.get("DHRA_SESSION_SECRET_PREVIOUS")
    return [previous, secret] if previous else [secret]  # itsdangerous signs with the last one


def make_serializer(secret: str) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(signing_keys(secret), salt="dhra-session")


def session_cookie_value(serializer: URLSafeTimedSerializer, user_id: str) -> str:
    # `sid` is a server-issued nonce inside the signed payload: logout
    # revokes by (user_id, sid), never by the cookie's raw text, which can
    # be written several ways (non-canonical base64) that all verify.
    # `iat` carries the issue time with sub-second precision: itsdangerous'
    # own timestamp is whole seconds, which is too coarse to tell a session
    # issued just after a password change from one issued just before it.
    return serializer.dumps({"user_id": user_id, "sid": secrets.token_urlsafe(9), "iat": time.time()})


def user_id_from_cookie(serializer: URLSafeTimedSerializer, cookie_value: str | None) -> str | None:
    if not cookie_value:
        return None
    try:
        data = serializer.loads(cookie_value, max_age=SESSION_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None
    user_id = data.get("user_id")
    return user_id if isinstance(user_id, str) else None


def session_from_cookie(serializer: URLSafeTimedSerializer, cookie_value: str | None) -> tuple[str, str] | None:
    """(user_id, session id) from a valid cookie. Cookies issued before
    `sid` existed fall back to their signed issue timestamp as the id."""
    if not cookie_value:
        return None
    try:
        data, issued = serializer.loads(cookie_value, max_age=SESSION_MAX_AGE, return_timestamp=True)
    except (BadSignature, SignatureExpired):
        return None
    user_id = data.get("user_id") if isinstance(data, dict) else None
    if not isinstance(user_id, str):
        return None
    sid = data.get("sid")
    return user_id, sid if isinstance(sid, str) else f"ts{int(issued.timestamp())}"


def session_issued_at(serializer: URLSafeTimedSerializer, cookie_value: str) -> float:
    """When a cookie that already passed `session_from_cookie` was signed.

    Cookies issued since `iat` was added carry the time with sub-second
    precision; older ones fall back to itsdangerous' whole-second timestamp,
    which is the resolution revocation had before."""
    data, issued = serializer.loads(cookie_value, max_age=SESSION_MAX_AGE, return_timestamp=True)
    precise = data.get("iat") if isinstance(data, dict) else None
    if isinstance(precise, (int, float)) and not isinstance(precise, bool):
        return float(precise)
    return issued.timestamp()
