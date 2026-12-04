"""Security fixes: upload limits, CSRF/Origin, auth gate, login throttling,
actor binding, redirect safety, cookie flags, hidden API docs, interpreter
limits."""

from __future__ import annotations

import asyncio
import pytest
from fastapi.testclient import TestClient

from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.security import AttemptLimiter, SecurityConfig, SecurityMiddleware

PW = "correct-horse-1"


def make(tmp_path, *, accounts=True, **cfg):
    kwargs = {"accounts_dir": tmp_path / "acc"} if accounts else {}
    return build_app(DHRARepo(tmp_path / "store"), session_secret="s" * 32, security=SecurityConfig(**cfg), **kwargs)


def signup(client, name="alice"):
    return client.post("/signup", data={"username": name, "password": PW, "password_confirm": PW}, follow_redirects=False)


def test_browser_resources_stay_on_site(tmp_path):
    c = TestClient(make(tmp_path, accounts=False))
    home = c.get("/")
    assert home.status_code == 200
    assert "fonts.googleapis.com" not in home.headers["content-security-policy"]
    interpreter = c.get("/interpreter/")
    assert interpreter.status_code == 200
    assert "fonts.googleapis.com" not in interpreter.text
    assert "/static/fonts/instrumentsans-latin.woff2" in interpreter.text


def test_denial_audit_omits_url_and_secret_values(tmp_path, caplog):
    c = TestClient(make(tmp_path, accounts=False))
    response = c.post("/ingest?token=do-not-log", data={"text": "private research text"},
                      headers={"Origin": "https://outside.example"})
    assert response.status_code == 403
    records = "\n".join(r.message for r in caplog.records if r.name == "dhra.security")
    assert '"event": "request_denied"' in records
    assert "do-not-log" not in records and "private research text" not in records


# -- 1. upload size ---------------------------------------------------------

def test_oversized_upload_rejected_by_declared_length(tmp_path):
    c = TestClient(make(tmp_path, accounts=False, max_upload_bytes=1024))
    r = c.post("/ingest", data={"source_id": "s"}, files={"file": ("a.txt", b"x" * 5000)})
    assert r.status_code == 413


def test_oversized_chunked_upload_rejected_while_streaming(tmp_path):
    c = TestClient(make(tmp_path, accounts=False, max_upload_bytes=1024))

    def body():
        for _ in range(20):
            yield b"x" * 512

    r = c.post("/ingest", content=body(), headers={"content-type": "application/x-www-form-urlencoded"})
    assert r.status_code == 413


def test_small_upload_still_works(tmp_path):
    c = TestClient(make(tmp_path, accounts=False, max_upload_bytes=1024 * 1024))
    r = c.post("/ingest", data={"source_id": "s", "text": "hello"}, follow_redirects=False)
    assert r.status_code == 303


# -- 3. CSRF / Origin -------------------------------------------------------

def test_cross_origin_post_refused_same_origin_and_no_origin_allowed(tmp_path):
    c = TestClient(make(tmp_path, accounts=False))
    data = {"source_id": "s", "text": "t"}
    assert c.post("/ingest", data=data, headers={"Origin": "https://evil.example"}, follow_redirects=False).status_code == 403
    assert c.post("/ingest", data=data, headers={"Origin": "null"}, follow_redirects=False).status_code == 403
    assert c.post("/ingest", data=data, headers={"Referer": "https://evil.example/x"}, follow_redirects=False).status_code == 403
    assert c.post("/ingest", data=data, headers={"Origin": "http://testserver"}, follow_redirects=False).status_code == 303
    assert c.post("/ingest", data=data, follow_redirects=False).status_code == 303


def test_allowed_origin_override(tmp_path):
    c = TestClient(make(tmp_path, accounts=False, allowed_origins=frozenset({"https://dhra.example"})))
    r = c.post("/ingest", data={"source_id": "s", "text": "t"},
               headers={"Origin": "https://dhra.example", "Sec-Fetch-Site": "cross-site"}, follow_redirects=False)
    assert r.status_code == 303


def test_origin_scheme_and_fetch_metadata_are_checked(tmp_path):
    c = TestClient(make(tmp_path, accounts=False, trust_proxy=True))
    data = {"source_id": "s", "text": "t"}
    assert c.post("/ingest", data=data, headers={"Origin": "https://testserver"}, follow_redirects=False).status_code == 403
    assert c.post("/ingest", data=data, headers={"Sec-Fetch-Site": "cross-site"}, follow_redirects=False).status_code == 403
    secure = {"Origin": "https://testserver", "X-Forwarded-Proto": "https"}
    assert c.post("/ingest", data=data, headers=secure, follow_redirects=False).status_code == 303


def test_websocket_origin_uses_http_equivalent_scheme():
    accepted = []
    sent = []

    async def app(scope, receive, send):
        accepted.append(scope["path"])

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "websocket.connect"}

    middleware = SecurityMiddleware(app, SecurityConfig())
    scope = {"type": "websocket", "scheme": "wss", "path": "/interpreter/ws/test",
             "headers": [(b"host", b"example.org"), (b"origin", b"https://example.org")]}
    asyncio.run(middleware(scope, receive, send))
    assert accepted == ["/interpreter/ws/test"] and not sent


def test_http_middleware_rejects_cross_site_without_origin():
    accepted = []
    sent = []

    async def app(scope, receive, send):
        accepted.append(scope["path"])

    async def send(message):
        sent.append(message)

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    middleware = SecurityMiddleware(app, SecurityConfig())
    scope = {"type": "http", "scheme": "https", "method": "POST", "path": "/ingest",
             "headers": [(b"host", b"example.org"), (b"sec-fetch-site", b"cross-site")]}
    asyncio.run(middleware(scope, receive, send))
    assert not accepted and sent[0]["status"] == 403


def test_malformed_origin_is_rejected_without_server_error():
    middleware = SecurityMiddleware(None, SecurityConfig())
    assert not middleware._origin_ok({"host": "example.org", "origin": "http://[bad"})
    assert not middleware._origin_ok({"host": "example.org", "referer": "http://[bad"})


# -- 2. auth gate -----------------------------------------------------------

def test_require_auth_gates_pages_posts_and_interpreter(tmp_path):
    c = TestClient(make(tmp_path, require_auth=True))
    r = c.get("/claims", follow_redirects=False)
    assert (r.status_code, r.headers["location"]) == (303, "/login")
    assert c.post("/ingest", data={"source_id": "s", "text": "t"}).status_code == 401
    assert c.post("/interpreter/rooms").status_code == 401
    assert c.get("/login").status_code == 200
    assert c.get("/static/css/dhra.css").status_code == 200
    with pytest.raises(Exception):  # refused before accept
        with c.websocket_connect("/interpreter/ws/abcdef12"):
            pass
    assert signup(c).status_code == 303
    assert c.get("/claims", follow_redirects=False).status_code == 200
    assert c.post("/interpreter/rooms").status_code == 200


def test_require_auth_without_accounts_or_secret_is_a_config_error(tmp_path):
    with pytest.raises(ValueError):
        build_app(DHRARepo(tmp_path / "s1"), security=SecurityConfig(require_auth=True))
    with pytest.raises(ValueError):
        build_app(DHRARepo(tmp_path / "s2"), accounts_dir=tmp_path / "a", security=SecurityConfig(require_auth=True))


def test_closed_signup(tmp_path):
    c = TestClient(make(tmp_path, signup_closed=True))
    assert c.get("/signup").status_code == 403
    assert signup(c).status_code == 403


# -- 5. login throttle ------------------------------------------------------

def test_login_lockout_after_repeated_failures(tmp_path):
    c = TestClient(make(tmp_path))
    signup(c)
    c.post("/logout")
    c.cookies.clear()
    codes = [c.post("/login", data={"username": "alice", "password": f"bad{i}"}).status_code for i in range(7)]
    assert codes[:5] == [200] * 5 and codes[5:] == [429, 429]
    # even the right password is refused while locked
    r = c.post("/login", data={"username": "alice", "password": PW})
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_signup_attempts_are_throttled(tmp_path):
    c = TestClient(make(tmp_path))
    codes = [c.post("/signup", data={"username": f"u{i}", "password": PW, "password_confirm": "x"}).status_code for i in range(7)]
    assert 429 in codes


def test_attempt_limiter_window():
    now = [0.0]
    lim = AttemptLimiter(2, 10, clock=lambda: now[0])
    lim.record("k"); lim.record("k")
    assert lim.blocked("k") and lim.retry_after("k") >= 1
    now[0] = 11
    assert not lim.blocked("k")


# -- 7. actor binding -------------------------------------------------------

def test_actor_comes_from_session_not_form(tmp_path):
    repo = DHRARepo(tmp_path / "store")
    app = build_app(repo, accounts_dir=tmp_path / "acc", session_secret="s" * 32, security=SecurityConfig())
    c = TestClient(app)
    signup(c, "alice")
    r = c.post("/ingest", data={"source_id": "s", "text": "hello"}, follow_redirects=False)
    item_id = r.headers["location"].rsplit("/", 1)[1]
    c.post("/annotate", data={"target_type": "item", "target_id": item_id, "text": "note", "actor": "mallory"})
    store = tmp_path / "acc" / "users"
    log = "".join(p.read_text() for p in store.rglob("events.jsonl"))
    assert "alice" in log and "mallory" not in log


# -- 8. open redirect -------------------------------------------------------

def test_lang_redirect_stays_on_site(tmp_path):
    c = TestClient(make(tmp_path, accounts=False))
    r = c.get("/lang/de", headers={"Referer": "https://evil.example/x"}, follow_redirects=False)
    assert r.headers["location"] == "/"
    r = c.get("/lang/de", headers={"Referer": "http://testserver/claims?x=1"}, follow_redirects=False)
    assert r.headers["location"] == "/claims?x=1"


# -- 9. cookies / logout ----------------------------------------------------

def test_cookie_secure_flag_and_logout_revokes(tmp_path):
    c = TestClient(make(tmp_path, trust_proxy=True))
    r = signup(c)
    assert "secure" not in r.headers["set-cookie"].lower()
    c.cookies.clear()
    r = c.post("/signup", data={"username": "bob", "password": PW, "password_confirm": PW},
               headers={"X-Forwarded-Proto": "https"}, follow_redirects=False)
    assert "secure" in r.headers["set-cookie"].lower()
    stolen = c.cookies.get("dhra_session")
    jar = {"Cookie": f"dhra_session={stolen}"}  # Secure cookie is not resent over plain http by the test client
    assert "signed in as bob" in c.get("/", headers=jar).text.lower().replace("\n", " ").replace("  ", " ") or "bob" in c.get("/", headers=jar).text
    c.post("/logout", headers=jar)
    c.cookies.clear()
    assert "bob" not in c.get("/", headers=jar).text


def test_forced_secure_cookie(tmp_path):
    c = TestClient(make(tmp_path, cookie_secure=True))
    assert "secure" in signup(c).headers["set-cookie"].lower()


# -- 10. docs hidden --------------------------------------------------------

@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/interpreter/docs", "/interpreter/openapi.json"])
def test_api_docs_not_exposed(tmp_path, path):
    assert TestClient(make(tmp_path, accounts=False)).get(path).status_code == 404


# -- 4. interpreter limits --------------------------------------------------

def test_interpreter_room_ids_and_caps(tmp_path):
    from dhra.interpreter import rooms

    c = TestClient(make(tmp_path, accounts=False))
    room_id = c.post("/interpreter/rooms").json()["room_id"]
    assert len(room_id) == 10 and rooms.valid_room_id(room_id)
    assert c.get(f"/interpreter/rooms/{room_id}").status_code == 200
    assert c.get("/interpreter/rooms/NOT-A-ROOM").status_code == 404
    assert c.post("/interpreter/tts", data={"text": "x" * 2001, "language": "en"}).status_code == 413
    old = rooms.MAX_ROOMS
    try:
        rooms.MAX_ROOMS = len(rooms.registry._rooms)
        assert c.post("/interpreter/rooms").status_code == 503
    finally:
        rooms.MAX_ROOMS = old


def _clear(lim):
    lim._active.clear(); lim._throttled.clear(); lim._overflow.clear()


def test_interpreter_rate_limit(tmp_path):
    from dhra.interpreter.api import app as iapp

    c = TestClient(make(tmp_path, accounts=False))
    _clear(iapp._room_limiter)
    codes = [c.post("/interpreter/rooms").status_code for _ in range(25)]
    assert codes.count(429) >= 1
    _clear(iapp._room_limiter)


def test_interpreter_websocket_cross_origin_refused(tmp_path):
    c = TestClient(make(tmp_path, accounts=False))
    with pytest.raises(Exception):
        with c.websocket_connect("/interpreter/ws/abcdef12", headers={"Origin": "https://evil.example"}):
            pass


# -- review follow-ups: revocation key, X-Forwarded-For, limiter saturation ---

def _alt_spellings(cookie: str) -> list[str]:
    """Other spellings of the same signed cookie (non-canonical base64: the
    last character's unused low bits are ignored by the decoder)."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
    return [cookie[:-1] + ch for ch in alphabet if ch != cookie[-1]]


def test_logout_revokes_every_spelling_of_the_cookie(tmp_path):
    from itsdangerous import BadSignature
    from dhra.web.session import make_serializer, session_from_cookie

    c = TestClient(make(tmp_path))
    signup(c, "carol")
    cookie = c.cookies.get("dhra_session")
    ser = make_serializer("s" * 32)
    valid_alts = [alt for alt in _alt_spellings(cookie) if session_from_cookie(ser, alt) is not None]
    c.post("/logout")
    c.cookies.clear()
    for variant in [cookie, *valid_alts]:
        assert "carol" not in c.get("/", headers={"Cookie": f"dhra_session={variant}"}).text
    # (valid_alts may be empty if the codec is strict -- the revocation key does not depend on it)
    assert session_from_cookie(ser, cookie) is not None


def test_revocation_is_per_session_not_per_user(tmp_path):
    c1, c2 = TestClient(make(tmp_path)), None
    app = c1.app
    c2 = TestClient(app)
    signup(c1, "dave")
    c2.post("/login", data={"username": "dave", "password": PW})
    first, second = c1.cookies.get("dhra_session"), c2.cookies.get("dhra_session")
    assert first != second
    c1.post("/logout")
    assert "dave" in c2.get("/").text  # other device stays signed in


def test_client_ip_reads_forwarded_for_from_the_right():
    from dhra.web.security import client_ip

    h = {"x-forwarded-for": "6.6.6.6, 10.0.0.9, 203.0.113.7"}
    assert client_ip(h, ("10.0.0.1", 0), False) == "10.0.0.1"          # header ignored without trusted proxy
    assert client_ip(h, ("10.0.0.1", 0), True, 1) == "203.0.113.7"      # what the proxy itself saw
    assert client_ip(h, ("10.0.0.1", 0), True, 2) == "10.0.0.9"         # two trusted hops
    assert client_ip({"x-forwarded-for": "spoof"}, ("10.0.0.1", 0), True, 1) == "spoof"
    assert client_ip({}, ("10.0.0.1", 0), True) == "10.0.0.1"


def test_spoofed_forwarded_for_cannot_dodge_login_lockout(tmp_path):
    c = TestClient(make(tmp_path, trust_proxy=True, proxy_hops=1))
    signup(c, "erin")
    c.post("/logout"); c.cookies.clear()
    codes = [c.post("/login", data={"username": "erin", "password": f"x{i}"},
                    headers={"X-Forwarded-For": f"9.9.9.{i}, 203.0.113.7"}).status_code for i in range(8)]
    assert 429 in codes


def _size(lim):
    return len(lim._active) + len(lim._throttled)


def test_limiter_full_table_hurts_neither_side():
    now = [0.0]
    lim = AttemptLimiter(2, 100, clock=lambda: now[0], max_keys=5)
    lim.record("victim"); lim.record("victim")
    assert lim.blocked("victim")
    for i in range(50):  # key spraying: one hit each, never throttled
        now[0] += 0.1
        lim.record(f"spray{i}")
    assert lim.blocked("victim")                 # throttled key is never evicted
    assert not lim.blocked("brand-new-key")      # newcomers are not locked out by a full table
    assert _size(lim) <= 5


def test_limiter_evicts_least_recently_used_unthrottled_key():
    now = [0.0]
    lim = AttemptLimiter(3, 100, clock=lambda: now[0], max_keys=3)
    for k in ("a", "b", "c"):
        lim.record(k); now[0] += 1
    lim.record("a"); now[0] += 1                 # a is now the most recently used
    lim.record("d")                              # evicts b (least recently used)
    assert set(lim._active) == {"c", "a", "d"}


def test_limiter_full_of_throttled_keys_counts_newcomers_in_a_limited_overflow_bucket():
    now = [0.0]
    lim = AttemptLimiter(1, 100, clock=lambda: now[0], max_keys=3)
    for k in ("a", "b", "c"):
        lim.record(k)
    assert all(lim.blocked(k) for k in ("a", "b", "c"))
    lim.record("late")                           # nothing evictable -> shared overflow window
    assert not lim.blocked("late")               # one stray key is not punished...
    for i in range(lim._overflow_max):
        lim.record(f"flood{i}")
    assert lim.blocked("another-unseen-key")     # ...but a flood closes the door for unseen keys
    assert all(lim.blocked(k) for k in ("a", "b", "c"))
    now[0] = 101                                 # everything expires -> recovers
    assert not lim.blocked("another-unseen-key") and not lim.blocked("a")


def test_limiter_throttled_key_returns_to_active_after_window_slides():
    now = [0.0]
    lim = AttemptLimiter(2, 10, clock=lambda: now[0])
    lim.record("k"); lim.record("k")
    assert "k" in lim._throttled and lim.blocked("k")
    now[0] = 11
    assert not lim.blocked("k") and "k" not in lim._throttled


def test_limiter_sweeps_expired_windows_rarely_not_per_request():
    now = [0.0]
    lim = AttemptLimiter(5, 10, clock=lambda: now[0], max_keys=3)
    for k in ("a", "b", "c"):
        lim.record(k)
    now[0] = 20                                   # all expired
    lim.record("d")                               # one sweep frees the space
    assert set(lim._active) == {"d"}


def test_ipv6_clients_share_one_slash64_bucket():
    from dhra.web.security import client_ip

    a = client_ip({}, ("2001:db8:1:2:aaaa::1", 0), False)
    b = client_ip({}, ("2001:db8:1:2:bbbb::9", 0), False)
    c = client_ip({}, ("2001:db8:1:3::1", 0), False)
    assert a == b and a != c and a.endswith("/64")
    assert client_ip({}, ("203.0.113.9", 0), False) == "203.0.113.9"
    # IPv6 forms that embed an IPv4 client are that client, not a shared /64
    assert client_ip({}, ("::ffff:203.0.113.9", 0), False) == "203.0.113.9"
    assert client_ip({}, ("2002:cb00:7109::1", 0), False) == "203.0.113.9"   # 6to4
    x = client_ip({}, ("::ffff:198.51.100.1", 0), False)
    assert x != client_ip({}, ("::ffff:198.51.100.2", 0), False)              # distinct clients stay distinct


# -- uploaded files are never run on this site's origin -----------------------

XSS_TEI = b"""<?xml version="1.0"?><TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>t</title></titleStmt></fileDesc></teiHeader>
<text><body><p>hello <script xmlns="http://www.w3.org/1999/xhtml">alert(document.domain)</script></p></body></text></TEI>"""


def _ingest(c, **files_or_data):
    r = c.post("/ingest", follow_redirects=False, **files_or_data)
    assert r.status_code == 303, r.text
    return r.headers["location"].rsplit("/", 1)[-1]


def test_uploaded_xml_pdf_and_text_are_downloads_not_pages(tmp_path):
    c = TestClient(make(tmp_path, accounts=False))
    for name, body in (("evil.xml", XSS_TEI), ("evil.txt", b"<script>alert(1)</script>")):
        item = _ingest(c, data={"source_id": "s"}, files={"file": (name, body)})
        r = c.get(f"/blob/{item}")
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/octet-stream"          # a browser renders application/tei+xml and runs XHTML script in it
        assert r.headers["content-disposition"].startswith("attachment")
        assert r.headers["content-security-policy"] == "default-src 'none'; sandbox"
        assert r.headers["x-content-type-options"] == "nosniff"


def test_uploaded_image_is_shown_but_sandboxed(tmp_path):
    import struct, zlib
    chunk = lambda tag, data: struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 8, 8, 8, 0, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(b"".join(b"\x00" + b"\xff" * 8 for _ in range(8)))) + chunk(b"IEND", b""))
    c = TestClient(make(tmp_path, accounts=False))
    item = _ingest(c, data={"source_id": "s"}, files={"file": ("page.png", png)})
    r = c.get(f"/blob/{item}")
    assert r.headers["content-type"] == "image/png" and "content-disposition" not in r.headers
    assert r.headers["content-security-policy"] == "default-src 'none'; sandbox"


def test_pages_carry_a_content_security_policy(tmp_path):
    c = TestClient(make(tmp_path, accounts=False))
    csp = c.get("/").headers["content-security-policy"]
    for part in ("default-src 'self'", "object-src 'none'", "base-uri 'self'", "form-action 'self'", "frame-ancestors 'self'"):
        assert part in csp


# -- accounts -----------------------------------------------------------------

def test_unknown_username_costs_the_same_hashing_as_a_wrong_password(tmp_path, monkeypatch):
    from dhra import accounts
    store = accounts.AccountStore(tmp_path / "acc")
    store.create_account("alice", PW)
    calls = []
    real = accounts.verify_password
    monkeypatch.setattr(accounts, "verify_password", lambda p, h: (calls.append(h), real(p, h))[1])
    for name in ("alice", "nobody"):
        with pytest.raises(accounts.AccountsError):
            store.authenticate(name, "wrong-password")
    assert len(calls) == 2 and all(h.startswith("pbkdf2_sha256$600000$") for h in calls)
    assert store.authenticate("alice", PW).username == "alice"


def test_username_and_password_limits(tmp_path):
    from dhra import accounts
    store = accounts.AccountStore(tmp_path / "acc")
    for name, pw in (("a" * 65, PW), ("bad\nname", PW), ("bob", "x" * 1025)):
        with pytest.raises(accounts.AccountsError):
            store.create_account(name, pw)
    store.create_account("bob", PW)
    with pytest.raises(accounts.AccountsError):
        store.authenticate("bob", PW + "x" * 2000)
