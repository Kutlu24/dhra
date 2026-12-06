"""Numbered speech from two people sharing one microphone stays attributable."""

from __future__ import annotations

from fastapi.testclient import TestClient

from dhra.interpreter import speech, translate
from dhra.interpreter.api.app import app
from dhra.interpreter.rooms import Participant, registry


class CapturingSocket:
    def __init__(self) -> None:
        self.messages: list[dict] = []

    async def send_json(self, message: dict) -> None:
        self.messages.append(message)


def test_two_speakers_share_a_room_with_ordered_labels(monkeypatch):
    monkeypatch.setattr(speech, "transcribe", lambda audio, filename, language: speech.Transcript("Hello", "test"))
    monkeypatch.setattr(translate, "translate", lambda text, target: "Translated")
    room = registry.create()
    listener = CapturingSocket()
    room.participants[1] = Participant(websocket=listener, language="en")
    room.participants[2] = Participant(websocket=CapturingSocket(), language="tr")
    try:
        with TestClient(app) as client:
            responses = []
            for speaker, language in ((1, "en"), (2, "tr")):
                response = client.post(
                    f"/rooms/{room.room_id}/speak",
                    data={"language": language, "speaker_number": speaker},
                    files={"audio": ("clip.webm", b"audio", "audio/webm")},
                )
                assert response.status_code == 200
                responses.append(response.json())
        assert [r["sequence"] for r in responses] == [1, 2]
        assert [r["speaker_number"] for r in responses] == [1, 2]
        assert [m["sequence"] for m in listener.messages] == [1, 2]
        assert [m["speaker_number"] for m in listener.messages] == [1, 2]
    finally:
        registry._rooms.pop(room.room_id, None)
