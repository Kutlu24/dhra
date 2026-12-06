"""The public demo can be looked at and nothing else."""

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.read_only import read_only

ROOT = Path(__file__).resolve().parents[2]


def test_when_it_is_on():
    assert read_only(False, {"RENDER": "true"}) and read_only(True, {"DHRA_READ_ONLY": "1"})
    assert not read_only(False, {}) and not read_only(True, {"RENDER": "true"})
    assert not read_only(False, {"RENDER": "true", "DHRA_READ_ONLY": "0"})


def test_visitors_see_the_examples_and_change_nothing(tmp_path, monkeypatch):
    store = tmp_path / "s"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "seed_demo_store.py")], check=True,
                   env={"DHRA_STORE_DIR": str(store), "PATH": "/usr/bin:/bin"})
    monkeypatch.setenv("DHRA_READ_ONLY", "1")
    monkeypatch.setenv("DHRA_LLM_MODELS", '[{"id":"x","base_url":"https://api.example.com/v1","model":"q","api_key":"k"}]')
    repo = DHRARepo(store)
    client = TestClient(build_app(repo, accounts_dir=tmp_path / "a", session_secret="s" * 40))
    before = repo.events.path.read_bytes()
    for path in ["/", "/claims", "/sources", "/evidence?q=bridge", "/trace", "/chat", "/discovery", "/review"]:
        assert client.get(path).status_code == 200, path
    assert "invented example" in client.get("/claims").text and "read-only demo" in client.get("/").text
    assert client.get("/interpreter/features").json() == {"tts": False, "rooms": False}
    for path in ["/ingest", "/chat", "/signup", "/login", "/discovery/search", "/interpreter/rooms", "/interpreter/tts"]:
        assert client.post(path, data={}).status_code == 403, path
    assert client.get("/compliance").status_code == 403
    assert repo.events.path.read_bytes() == before
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/interpreter/ws/abc"):
            pass
