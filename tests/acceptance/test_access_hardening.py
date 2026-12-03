"""Sessions, admission, model access, local-only serving, logs and recovery."""

from __future__ import annotations

import io
import ipaddress
import json
import logging
import os
import subprocess
import sys
import tarfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dhra.accounts import AccountStore
from dhra.event_watch import is_public_address
from dhra.llm import LLMClient
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.auth_routes import RedactSecretsInAccessLog
from dhra.web.oidc import OIDCClient, Provider
from dhra.web.security import SecurityConfig
from tests.acceptance.test_sign_in_and_erasure import SECRET, SITE, FakeMailer, FakeProvider, browser, connect, external

ROOT = Path(__file__).resolve().parents[2]


def _site(tmp_path):
    idp = FakeProvider()
    providers = {"switch": Provider("switch", "SWITCH", idp.issuer, "client-1", "s", affiliations=frozenset({"unibe.ch"})),
                 "google": Provider("google", "Google", idp.issuer, "client-1", "s")}
    mailer = FakeMailer()
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "acc", session_secret=SECRET, public_url=SITE,
                    mailer=mailer, sign_in_providers=providers, oidc_client=OIDCClient(idp),
                    security=SecurityConfig(require_auth=True))
    return app, mailer, idp


def _member(idp, email="m@example.org"):
    idp.claims = {"sub": "sw-1", "email": email, "email_verified": True, "swissEduIDLinkedAffiliation": ["staff@unibe.ch"]}


def test_healthz_is_public_and_reveals_no_configuration(tmp_path):
    app, _, _ = _site(tmp_path)
    client = browser(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert client.get("/claims").status_code in (302, 303, 307)


# -- logout --------------------------------------------------------------------

def test_a_replayed_logout_writes_nothing_more(tmp_path):
    app, _, idp = _site(tmp_path)
    _member(idp)
    client, _, _ = external(app, idp, "switch")
    cookie = client.cookies.get("dhra_session")
    for _ in range(5):
        browser(app).post("/logout", headers={"Cookie": f"dhra_session={cookie}"})
    log = (tmp_path / "acc" / "accounts.jsonl").read_text()
    assert log.count("account.session_ended") == 1


# -- membership cannot be walked around ----------------------------------------

def test_a_member_account_gets_no_password_by_mail(tmp_path):
    app, mailer, idp = _site(tmp_path)
    _member(idp)
    external(app, idp, "switch")
    for route in ("/password/forgot", "/signup/email"):
        assert browser(app).post(route, data={"email": "m@example.org"}).status_code == 200
    assert not mailer.sent


def test_a_password_set_before_does_not_open_a_member_account(tmp_path):
    app, mailer, idp = _site(tmp_path)
    _member(idp)
    external(app, idp, "switch")
    store = AccountStore(tmp_path / "acc")
    store.set_password(store.accounts()[0].user_id, "password-123")
    client = browser(app)
    response = client.post("/login", data={"username": "m@example.org", "password": "password-123"})
    assert response.status_code == 403 and "dhra_session" not in client.cookies


def test_a_second_provider_does_not_open_a_member_account(tmp_path):
    app, _, idp = _site(tmp_path)
    _member(idp)
    client, _, _ = external(app, idp, "switch")
    idp.claims = {"sub": "g-1", "email": "m@gmail.example", "email_verified": True}
    query, _ = connect(client, idp, "google", password="")
    assert client.get("/auth/google/callback", params=query).status_code == 303
    other, response, _ = external(app, idp, "google")
    assert response.status_code == 403 and "dhra_session" not in other.cookies


def test_the_member_connection_cannot_be_removed_to_shed_the_check(tmp_path):
    app, mailer, idp = _site(tmp_path)
    _member(idp)
    client, _, _ = external(app, idp, "switch")
    idp.claims = {"sub": "g-1", "email": "m@gmail.example", "email_verified": True}
    query, _ = connect(client, idp, "google", password="")
    client.get("/auth/google/callback", params=query)
    assert client.post("/account/disconnect/switch").status_code == 403
    assert {p for p, _ in AccountStore(tmp_path / "acc").accounts()[0].identities} == {"switch", "google"}
    browser(app).post("/password/forgot", data={"email": "m@example.org"})
    assert not [m for m in mailer.sent if "/password/reset" in str(m)]


def test_removing_another_provider_does_not_renew_a_member_session(tmp_path):
    app, _, idp = _site(tmp_path)
    _member(idp)
    client, _, _ = external(app, idp, "switch")
    idp.claims = {"sub": "g-1", "email": "m@gmail.example", "email_verified": True}
    query, _ = connect(client, idp, "google", password="")
    client.get("/auth/google/callback", params=query)
    response = client.post("/account/disconnect/google")
    assert response.status_code == 303 and response.headers["location"] == "/login"
    assert client.get("/account").status_code == 303


def test_a_reset_link_mailed_before_connecting_does_not_open_a_member_account(tmp_path):
    app, mailer, idp = _site(tmp_path)
    store = AccountStore(tmp_path / "acc")
    account = store.create_email_account("m@example.org", "password-123")
    browser(app).post("/password/forgot", data={"email": "m@example.org"})
    token = parse_qs(urlsplit(mailer.link()).query)["token"][0]
    store.link_identity(account.user_id, "switch", "sw-1")
    client = browser(app)
    response = client.post("/password/reset", data={"token": token, "password": "password-456", "password_confirm": "password-456"})
    assert response.status_code == 400 and "dhra_session" not in client.cookies
    assert client.get("/password/reset", params={"token": token}).status_code == 400


def test_an_old_sign_up_link_does_not_open_a_member_account(tmp_path):
    app, mailer, idp = _site(tmp_path)
    browser(app).post("/signup/email", data={"email": "m@example.org"})
    token = parse_qs(urlsplit(mailer.link()).query)["token"][0]
    _member(idp)
    external(app, idp, "switch")
    client = browser(app)
    client.post("/signup/confirm", data={"token": token, "password": "password-456", "password_confirm": "password-456"})
    assert "dhra_session" not in client.cookies
    assert len(AccountStore(tmp_path / "acc").accounts()) == 1


# -- models ---------------------------------------------------------------------

def test_reserved_models_are_for_members_only(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_LLM_MODELS", json.dumps([
        {"id": "gpu", "base_url": "https://gpu.example/v1", "model": "gpu-model", "api_key": "k", "label": "GPU model"},
        {"id": "open", "base_url": "https://open.example/v1", "model": "open-model", "api_key": "k", "label": "Open model"}]))
    monkeypatch.delenv("DHRA_GLM_BASE_URL", raising=False)
    monkeypatch.setenv("DHRA_MEMBERS_ONLY_MODELS", "gpu")
    monkeypatch.setattr(LLMClient, "complete", lambda self, messages, **kw: f"answer-from-{self.config.model}")
    app, _, idp = _site(tmp_path)

    _member(idp)
    member, _, _ = external(app, idp, "switch")
    assert "GPU model" in member.get("/account").text

    idp.claims = {"sub": "g-9", "email": "x@gmail.example", "email_verified": True}
    outsider, _, _ = external(app, idp, "google")
    assert "GPU model" not in outsider.get("/account").text
    assert outsider.post("/llm/select", data={"profile": "gpu"}).status_code == 400
    outsider.cookies.set("dhra_llm", "gpu")
    assert outsider.post("/assistant/research-questions", data={"context_query": "x", "actor": "y"}).status_code == 409


# -- this computer only --------------------------------------------------------

def test_a_local_server_refuses_foreign_host_names(tmp_path):
    app = build_app(DHRARepo(tmp_path / "s"), security=SecurityConfig().local_only())
    foreign = TestClient(app, base_url="http://rebind.attacker.example")
    assert foreign.get("/export/corpus.zip").status_code == 421
    assert foreign.post("/ingest", data={"source_id": "s", "text": "planted"},
                        headers={"Origin": "http://rebind.attacker.example"}).status_code == 421
    for base in ("http://127.0.0.1:8420", "http://localhost:8420", "http://[::1]:8420"):
        assert TestClient(app).get("/", headers={"Host": urlsplit(base).netloc}).status_code == 200


def test_local_only_keeps_named_origins_and_leaves_login_deployments_alone():
    named = SecurityConfig(allowed_origins=frozenset({"https://box.tailnet.example"})).local_only()
    assert "box.tailnet.example" in named.allowed_hosts
    assert not SecurityConfig(require_auth=True).local_only().allowed_hosts


# -- interpreter ----------------------------------------------------------------

def test_joining_unknown_rooms_is_limited_like_creating_them(tmp_path):
    from dhra.interpreter.api import app as interpreter
    from dhra.interpreter.rooms import registry

    interpreter._room_limiter.__init__(20, 60)
    client = TestClient(build_app(DHRARepo(tmp_path / "s"), security=SecurityConfig()))
    opened, refused = [], 0
    try:
        for number in range(25):
            manager = client.websocket_connect(f"/interpreter/ws/{number:010x}", headers={"origin": "http://testserver"})
            socket = manager.__enter__()
            opened.append(manager)
            socket.send_json({"language": "en"})
            try:
                socket.receive_json()
            except WebSocketDisconnect as closed:
                assert closed.code == 4429
                refused += 1
        assert refused == 5
    finally:
        for manager in reversed(opened):
            manager.__exit__(None, None, None)
        registry._rooms.clear()
        interpreter._room_limiter.__init__(20, 60)


# -- smaller guards ----------------------------------------------------------------

@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "64:ff9b::7f00:1", "64:ff9b:1::a00:1", "::ffff:10.0.0.1", "224.0.0.1"])
def test_non_public_addresses(address):
    assert not is_public_address(ipaddress.ip_address(address))


def test_search_terms_stay_out_of_the_access_log():
    record = logging.LogRecord("uvicorn.access", 20, "", 0, "%s", ("/evidence?q=a+private+name&x=1",), None)
    RedactSecretsInAccessLog().filter(record)
    assert "private" not in record.getMessage()


def test_the_agent_surface_offers_no_approval_tool(tmp_path):
    import asyncio

    from dhra.mcp_server import build_mcp_server

    server = build_mcp_server(DHRARepo(tmp_path / "s"))
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert "search_evidence" in names and not names & {"grant_approval", "deny_approval"}


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX file locks")
def test_several_processes_append_without_losing_or_repeating_numbers(tmp_path):
    code = ("import sys; from dhra.store.events import EventLog\n"
            "log = EventLog(sys.argv[1], allowed_types=frozenset({'x'}))\n"
            "[log.append('x') for _ in range(40)]")
    path = tmp_path / "events.jsonl"
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    workers = [subprocess.Popen([sys.executable, "-c", code, str(path)], env=env) for _ in range(4)]
    assert [w.wait(timeout=60) for w in workers] == [0] * 4
    assert [json.loads(line)["seq"] for line in path.read_text().splitlines()] == list(range(1, 161))


# -- restore ------------------------------------------------------------------------

def _restore(tmp_path, archive: Path):
    data = tmp_path / "data"
    (data / "accounts").mkdir(parents=True, exist_ok=True)
    (data / "accounts" / "old").write_text("old")
    fake = tmp_path / "bin"
    fake.mkdir(exist_ok=True)
    (fake / "docker").write_text('#!/bin/sh\n[ "$2" = run ] || exit 0\nfor last; do :; done\n'
                                 f'exec sh -c "$(printf %s "$last" | sed "s#/data#{data}#g")"\n')
    (fake / "docker").chmod(0o755)
    result = subprocess.run(["sh", str(ROOT / "deploy/vm/restore.sh"), str(archive), "--yes"], capture_output=True, text=True,
                            env={**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}, timeout=60)
    return data, result


def _archive(path: Path, size: int = 10) -> Path:
    with tarfile.open(path, "w:gz") as tar:
        for name, body in (("accounts/new", b"new"), ("store/blob", os.urandom(size))):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return path


@pytest.mark.skipif(sys.platform == "win32", reason="shell script")
def test_restore_replaces_the_data(tmp_path):
    data, result = _restore(tmp_path, _archive(tmp_path / "b.tar.gz"))
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in (data / "accounts").iterdir()) == ["new"]
    assert not (data / ".restoring").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="shell script")
def test_a_restore_that_cannot_unpack_keeps_the_data(tmp_path):
    archive = _archive(tmp_path / "b.tar.gz", 100_000)
    (tmp_path / "bin").mkdir()
    fake_tar = tmp_path / "bin" / "tar"  # lists the archive fine, then runs out of room while unpacking
    fake_tar.write_text('#!/bin/sh\ncase "$*" in *-xzf*) exit 2;; esac\nexec /usr/bin/tar "$@"\n')
    fake_tar.chmod(0o755)
    data, result = _restore(tmp_path, archive)
    assert result.returncode == 1
    assert (data / "accounts" / "old").read_text() == "old"
    assert not (data / ".restoring").exists()
