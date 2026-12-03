"""Recordings need a consent declaration, stay on the server and can be erased."""

import time

import pytest
from fastapi.testclient import TestClient

from dhra import audio
from dhra.repo import DHRARepo
from dhra.web.app import build_app

WAV = b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 40


def test_consent_and_a_real_recording_format_are_required(tmp_path):
    repo = DHRARepo(tmp_path)
    with pytest.raises(audio.AudioError, match="consent"):
        audio.add_recording(repo, WAV, consent=False, actor="r")
    with pytest.raises(audio.AudioError, match="not a recording"):
        audio.add_recording(repo, b"#!/bin/sh", consent=True, actor="r")
    assert not list(repo.events.read_all())


def test_upload_transcribe_and_withdraw(tmp_path, monkeypatch):
    monkeypatch.setattr(audio, "transcribe_local", lambda data, language: ([(0.0, "Merhaba"), (3725.4, "Tokat")], "fake", "1"))
    repo = DHRARepo(tmp_path)
    monkeypatch.setenv("DHRA_SINGLE_USER", "1")
    client = TestClient(build_app(repo))
    files = {"file": ("x.wav", WAV)}
    assert client.post("/audio", files=files).status_code == 400
    assert client.post("/audio", files=files, data={"consent": "yes", "reference": "Interview 1"}, follow_redirects=False).status_code == 303
    for _ in range(100):
        page = client.get("/audio").text
        if "[01:02:05] Tokat" in page:
            break
        time.sleep(0.05)
    assert "[00:00:00] Merhaba" in page and "[01:02:05] Tokat" in page
    item_id = next(iter(repo.projection().items))
    blob = client.get(f"/blob/{item_id}")
    assert blob.headers["content-type"] == "audio/wav" and blob.content == WAV
    assert client.post(f"/audio/{item_id}/withdraw").status_code == 400
    assert client.post(f"/audio/{item_id}/withdraw", data={"confirm": "yes"}, follow_redirects=False).status_code == 303
    assert not repo.projection().items and "Merhaba" not in repo.events.path.read_text()
    assert not [p for p in (tmp_path / "blobs").rglob("*") if p.is_file()]
    with pytest.raises(audio.AudioError):  # a job still running must not bring it back
        audio.add_transcript(repo, item_id, [(0.0, "Merhaba")], producer="fake", version="1")


@pytest.mark.parametrize("accounts", [True, False])
def test_visitors_of_a_shared_space_can_neither_add_nor_erase(tmp_path, accounts):
    repo = DHRARepo(tmp_path / "s")
    item_id = audio.add_recording(repo, WAV, consent=True, actor="owner")
    kw = {"accounts_dir": tmp_path / "a", "session_secret": "s" * 40} if accounts else {}
    client = TestClient(build_app(repo, **kw))
    assert "Sign in to work with recordings" in client.get("/audio").text and item_id not in client.get("/audio").text
    assert client.post("/audio", files={"file": ("x.wav", WAV)}, data={"consent": "yes"}).status_code == 403
    assert client.post(f"/audio/{item_id}/withdraw", data={"confirm": "yes"}).status_code == 403
    assert client.post(f"/audio/{item_id}/transcribe").status_code == 403
    assert item_id in repo.projection().items


def test_the_decoder_runs_confined(tmp_path):
    from dhra import sandbox

    model, blob = tmp_path / "snapshot", tmp_path / "blobs" / "abc"
    model.mkdir(), blob.parent.mkdir(), blob.write_bytes(b"m")
    (model / "model.bin").symlink_to(blob)
    command, environment = audio.worker_command(tmp_path / "work" / "recording", str(model), "", 1, tmp_path / "work" / "out.json")
    if sandbox.abi():
        assert sandbox.__file__ in command and str(model) in command and str(blob) in command
        assert str(tmp_path) not in command
    assert not any(k.endswith("API_KEY") or "SECRET" in k for k in environment)


def _cached_model():
    from faster_whisper.utils import download_model

    for size in ("tiny", "base", "small"):
        try:
            download_model(size, local_files_only=True)
        except Exception:  # noqa: BLE001
            continue
        return size
    return None


@pytest.mark.skipif(_cached_model() is None, reason="no Whisper model cached")
def test_real_worker_handles_silence(monkeypatch):
    import io
    import wave

    from dhra.interpreter.config import settings

    monkeypatch.setattr(settings, "whisper_model_size", _cached_model())
    data = io.BytesIO()
    with wave.open(data, "wb") as out:
        out.setnchannels(1), out.setsampwidth(2), out.setframerate(16000), out.writeframes(b"\0\0" * 16000)
    assert audio.transcribe_local(data.getvalue())[0] == []
    monkeypatch.setattr(audio, "MAX_SECONDS", 0)
    with pytest.raises(audio.AudioError, match="longer"):
        audio.transcribe_local(data.getvalue())
