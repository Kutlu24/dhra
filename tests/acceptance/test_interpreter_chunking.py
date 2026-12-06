"""Browser regression for uninterrupted speech in a live interpreting room."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest


pytestmark = pytest.mark.e2e
FRONTEND = Path(__file__).resolve().parents[2] / "src/dhra/interpreter/frontend/index.html"


def test_uninterrupted_speech_is_sent_in_several_chunks(page):
    sent: list[str] = []

    def respond(route):
        path = urlsplit(route.request.url).path
        if path == "/interpreter/":
            route.fulfill(body=FRONTEND.read_text(), content_type="text/html")
        elif path == "/interpreter/features":
            route.fulfill(body=json.dumps({"tts": True, "rooms": True}), content_type="application/json")
        elif path == "/interpreter/rooms" and route.request.method == "POST":
            route.fulfill(body='{"room_id":"abcdef1234"}', content_type="application/json")
        elif path == "/interpreter/rooms/abcdef1234/speak":
            sent.append(route.request.post_data or "")
            route.fulfill(body='{"skipped":false}', content_type="application/json")
        else:
            route.fulfill(status=404)

    page.route("https://interpreter.test/**", respond)
    page.add_init_script("""
        // Simulate a hidden tab whose JavaScript timer stops running.
        window.setInterval = () => 0;
        Object.defineProperty(navigator, 'mediaDevices', {value: {
          getUserMedia: async () => ({getTracks: () => [{stop() {}}]})
        }});
        window.AudioContext = class {
          createMediaStreamSource() { return {connect() {}}; }
          createAnalyser() { return {fftSize: 1024, getFloatTimeDomainData(buf) {buf.fill(0.1);}}; }
          close() {}
        };
        window.MediaRecorder = class {
          static isTypeSupported() { return true; }
          constructor() { this.state = 'inactive'; this.mimeType = 'audio/webm'; }
          start(timeslice) {
            this.state = 'recording';
            this.timer = setTimeout(() => {
              if (this.state === 'recording') {
                this.ondataavailable?.({data: new Blob(['speech'], {type: this.mimeType})});
              }
            }, timeslice);
          }
          stop() {
            clearTimeout(this.timer);
            this.state = 'inactive';
            this.ondataavailable?.({data: new Blob(['speech'], {type: this.mimeType})});
            setTimeout(() => this.onstop?.(), 0);
          }
        };
        window.WebSocket = class {
          constructor() { setTimeout(() => this.onopen?.(), 0); }
          send() {}
          close() { this.onclose?.(); }
        };
    """)
    page.goto("https://interpreter.test/interpreter/", wait_until="domcontentloaded")
    page.locator("#createBtn").click()
    page.locator("#micBar:not(.hidden)").wait_for()
    page.locator("#micBtn").click()

    # No silence at all: two timed cuts must still reach the translation API.
    page.wait_for_timeout(8500)
    assert len(sent) >= 2

    # Stopping after another short phrase flushes the final partial segment.
    page.locator("#speaker2Btn").click()
    page.locator("#speakerLanguageSelect").select_option("tr")
    page.wait_for_timeout(500)
    page.locator("#micBtn").click()
    page.wait_for_timeout(200)
    assert len(sent) >= 3
    assert 'name="speaker_number"\r\n\r\n2' in sent[-1]
    assert 'name="language"\r\n\r\ntr' in sent[-1]


def test_quiet_microphone_sends_a_segment_after_a_pause(page):
    sent: list[str] = []

    def respond(route):
        path = urlsplit(route.request.url).path
        if path == "/interpreter/":
            route.fulfill(body=FRONTEND.read_text(), content_type="text/html")
        elif path == "/interpreter/features":
            route.fulfill(body='{"tts":false,"rooms":true}', content_type="application/json")
        elif path == "/interpreter/rooms" and route.request.method == "POST":
            route.fulfill(body='{"room_id":"abcdef1234"}', content_type="application/json")
        elif path == "/interpreter/rooms/abcdef1234/speak":
            sent.append(route.request.post_data or "")
            route.fulfill(body='{"skipped":false}', content_type="application/json")
        else:
            route.fulfill(status=404)

    page.route("https://interpreter.test/**", respond)
    page.add_init_script("""
        let samples = 0;
        Object.defineProperty(navigator, 'mediaDevices', {value: {
          getUserMedia: async () => ({getTracks: () => [{stop() {}}]})
        }});
        window.AudioContext = class {
          createMediaStreamSource() { return {connect() {}}; }
          createAnalyser() { return {fftSize: 1024, getFloatTimeDomainData(buf) {
            samples++;
            buf.fill(samples < 30 ? 0.012 : 0);
          }}; }
          close() {}
        };
        window.MediaRecorder = class {
          static isTypeSupported() { return true; }
          constructor() { this.state = 'inactive'; this.mimeType = 'audio/webm'; }
          start() { this.state = 'recording'; }
          stop() {
            this.state = 'inactive';
            this.ondataavailable?.({data: new Blob(['speech'], {type: this.mimeType})});
            setTimeout(() => this.onstop?.(), 0);
          }
        };
        window.WebSocket = class {
          constructor() { setTimeout(() => this.onopen?.(), 0); }
          send() {}
          close() { this.onclose?.(); }
        };
    """)
    page.goto("https://interpreter.test/interpreter/", wait_until="domcontentloaded")
    page.locator("#createBtn").click()
    page.locator("#micBar:not(.hidden)").wait_for()
    page.locator("#micBtn").click()
    page.wait_for_timeout(2000)
    assert len(sent) == 1
