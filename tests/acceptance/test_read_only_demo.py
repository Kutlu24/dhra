"""The public demo can be looked at and nothing else."""

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from dhra.repo import DHRARepo
from dhra.interpreter.config import settings as interpreter_settings
from dhra.web.app import build_app
from dhra.web.read_only import demo_interpreter_enabled, read_only

ROOT = Path(__file__).resolve().parents[2]


def test_when_it_is_on():
    assert read_only(False, {"RENDER": "true"}) and read_only(True, {"DHRA_READ_ONLY": "1"})
    assert not read_only(False, {}) and not read_only(True, {"RENDER": "true"})
    assert not read_only(False, {"RENDER": "true", "DHRA_READ_ONLY": "0"})
    assert demo_interpreter_enabled(False, {"RENDER": "true"})
    assert not demo_interpreter_enabled(False, {"RENDER": "true", "DHRA_DEMO_INTERPRETER": "0"})


def test_visitors_see_the_examples_and_change_nothing(tmp_path, monkeypatch):
    store = tmp_path / "s"
    subprocess.run([sys.executable, str(ROOT / "scripts" / "seed_demo_store.py")], check=True,
                   env={"DHRA_STORE_DIR": str(store), "PATH": "/usr/bin:/bin"})
    monkeypatch.setenv("DHRA_READ_ONLY", "1")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.setenv("DHRA_LLM_MODELS", '[{"id":"x","base_url":"https://api.example.com/v1","model":"q","api_key":"k"}]')
    repo = DHRARepo(store)
    client = TestClient(build_app(repo, accounts_dir=tmp_path / "a", session_secret="s" * 40))
    before = repo.events.path.read_bytes()
    for path in ["/", "/claims", "/sources", "/evidence?q=bridge", "/trace", "/chat", "/discovery", "/review"]:
        assert client.get(path).status_code == 200, path
    assert "invented example" in client.get("/claims").text and "read-only demo" in client.get("/").text
    assert client.get("/interpreter/features").json() == {"tts": False, "rooms": False, "room_unavailable": "read_only"}
    for path in ["/ingest", "/chat", "/signup", "/login", "/discovery/search", "/interpreter/rooms", "/interpreter/tts"]:
        assert client.post(path, data={}).status_code == 403, path
    assert client.get("/compliance").status_code == 403
    assert repo.events.path.read_bytes() == before
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/interpreter/ws/abc"):
            pass


def test_public_demo_allows_only_ephemeral_interpreter_rooms(tmp_path, monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    monkeypatch.setenv("DHRA_READ_ONLY", "1")
    monkeypatch.setenv("DHRA_DEMO_INTERPRETER", "1")
    monkeypatch.setattr(interpreter_settings, "gpustack_base_url", "https://gpu.unibe.ch/v1")
    monkeypatch.setattr(interpreter_settings, "gpustack_api_key", None)
    client = TestClient(build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a", session_secret="s" * 40))

    assert client.get("/interpreter/features").json() == {
        "tts": False, "rooms": False, "room_unavailable": "gpu_stack_not_configured",
    }
    monkeypatch.setattr(interpreter_settings, "gpustack_api_key", "test-key")
    assert client.get("/interpreter/features").json() == {"tts": False, "rooms": True, "room_unavailable": ""}
    room_id = client.post("/interpreter/rooms").json()["room_id"]
    assert client.post(f"/interpreter/rooms/{room_id}/speak", data={}).status_code == 422
    with client.websocket_connect(f"/interpreter/ws/{room_id}", headers={"Origin": "http://testserver"}) as socket:
        socket.send_json({"type": "join", "language": "en"})
        assert socket.receive_json()["type"] == "presence"
    assert client.post("/chat", data={}).status_code == 403
    assert client.post("/interpreter/tts", data={}).status_code == 403
