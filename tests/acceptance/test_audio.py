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
