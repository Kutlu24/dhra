"""Findings of the security check: sessions across restarts, caching, error
messages, unreadable or hostile uploads, tampered form fields."""

from __future__ import annotations

import json
import subprocess

import pytest
import requests
from fastapi.testclient import TestClient

from dhra.llm import LLMClient, LLMConfig, LLMError
from dhra.repo import DHRARepo
from dhra import transcribe
from dhra.transcribe import PdfToTextTranscriber
from dhra.web.app import build_app

SITE = "https://testserver"
SECRET = "s" * 32


def app_at(tmp_path):
    return build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", session_secret=SECRET)


def user(app):
    c = TestClient(app, base_url=SITE, follow_redirects=False, raise_server_exceptions=False)
    r = c.post("/signup", data={"username": "anna", "password": "password-123", "password_confirm": "password-123"})
    assert r.status_code == 303
    return c


def test_a_logged_out_cookie_stays_useless_after_a_restart(tmp_path):
    app = app_at(tmp_path)
    c = user(app)
    kept = c.cookies.get("dhra_session")
    other = TestClient(app, base_url=SITE, follow_redirects=False)
    other.post("/login", data={"username": "anna", "password": "password-123"})
    c.post("/logout")
    restarted = TestClient(app_at(tmp_path), base_url=SITE, follow_redirects=False)
    restarted.cookies.set("dhra_session", kept)
    assert restarted.get("/account").status_code == 303
    restarted.cookies.clear()
    restarted.cookies.set("dhra_session", other.cookies.get("dhra_session"))
    assert restarted.get("/account").status_code == 200  # the other device stays signed in


def test_pages_for_a_signed_in_person_are_not_cached(tmp_path):
    c = user(app_at(tmp_path))
    assert c.get("/account").headers["cache-control"] == "no-store"
    assert "no-store" not in c.get("/static/css/dhra.css").headers.get("cache-control", "")


def test_model_errors_do_not_reveal_the_backend():
    class Broken:
        def post(self, *a, **k):
            raise requests.exceptions.ConnectionError("HTTPSConnectionPool(host='secret.internal', port=443)")

    with pytest.raises(LLMError) as error:
        LLMClient(LLMConfig("https://secret.internal/v1", "key", "m"), session=Broken()).complete([])
    assert "secret.internal" not in str(error.value) and "ConnectionError" in str(error.value)


@pytest.mark.parametrize("name,data,status", [
    ("a.pdf", b"not a pdf", 400),
    ("a.xml", b"<a><b></a>", 400),
    ("a.xml", b'<!DOCTYPE t [<!ENTITY x SYSTEM "file:///etc/passwd">]><t>&x;</t>', 400),
    ("a.xml", b'<!DOCTYPE q [<!ENTITY a "' + b"a" * 50000 + b'">]><t>' + b"&a;" * 3000 + b"</t>", 400),
    ("a.png", b"\x89PNG", 400),  # not an image: no engine could ever read it
])
def test_unreadable_and_hostile_files_are_refused_and_leave_nothing(tmp_path, name, data, status, monkeypatch):
    if name.endswith(".png"):  # a server without an OCR program
        def missing(*a, **k):
            raise FileNotFoundError("tesseract")

        monkeypatch.setattr(subprocess, "run", missing)
    c = user(app_at(tmp_path))
    r = c.post("/ingest", data={"source_id": "x"}, files={"file": (name, data, "application/octet-stream")})
    assert r.status_code == status, r.text
    store = next((tmp_path / "accounts" / "users").iterdir()) / "store"
    assert not list(DHRARepo(store).events.read_all())
    assert not [p for p in (store / "blobs").rglob("*") if p.is_file()]


def test_source_details_have_a_length_limit(tmp_path):
    c = user(app_at(tmp_path))
    assert c.post("/ingest", data={"source_id": "s" * 501, "text": "t"}).status_code == 400


def test_pdf_reading_is_stopped_after_a_while(tmp_path, monkeypatch):
    assert transcribe.PROGRAM_TIMEOUT == 120
    hanging = tmp_path / "pdftotext"
    hanging.write_text('#!/bin/sh\n[ "$1" = -v ] && exit 0\nexec sleep 30\n')
    hanging.chmod(0o755)
    monkeypatch.setattr(transcribe, "PROGRAM_TIMEOUT", 0.5)
    with pytest.raises(subprocess.TimeoutExpired):
        PdfToTextTranscriber(str(hanging)).transcribe(b"%PDF")


@pytest.mark.parametrize("line", ["a,b,x,y", "a,b,0,1", "too,few"])
def test_a_claim_cannot_be_stored_with_evidence_that_is_not_there(tmp_path, line):
    c = user(app_at(tmp_path))
    for independence in ("false", "true"):
        r = c.post("/claims/assess", data={"claim_id": "c", "claim_text": "t", "supporting": line, "run_independence": independence})
        assert r.status_code == 400
    assert c.get("/claims/c").status_code == 404 and c.get("/claims").status_code == 200


@pytest.mark.parametrize("history", [
    "5", "[1]", '{"a":1}', "[" * 100000 + "]" * 100000,
    json.dumps([{"role": "assistant", "evidence": [{"locator": "x"}, 3]}]),
    json.dumps([{"role": "assistant", "evidence": 7, "text": ["x"]}]),
])
def test_a_tampered_chat_history_does_not_break_the_page(tmp_path, history):
    c = user(app_at(tmp_path))
    assert c.post("/chat", data={"message": "q", "history_json": history}).status_code == 200
