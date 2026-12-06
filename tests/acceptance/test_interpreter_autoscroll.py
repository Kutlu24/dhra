"""The page follows new interpreter lines while preserving manual reading position."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlsplit

import pytest


pytestmark = pytest.mark.e2e
FRONTEND = Path(__file__).resolve().parents[2] / "src/dhra/interpreter/frontend/index.html"


@pytest.mark.parametrize("width,height", [(760, 560), (390, 720)])
def test_new_lines_follow_page_scroll_until_listener_scrolls_up(page, width, height):
    page.set_viewport_size({"width": width, "height": height})

    def respond(route):
        path = urlsplit(route.request.url).path
        if path == "/interpreter/":
            route.fulfill(body=FRONTEND.read_text(), content_type="text/html")
        elif path == "/interpreter/features":
            route.fulfill(body='{"tts":false,"rooms":true}', content_type="application/json")
        elif path == "/interpreter/rooms":
            route.fulfill(body='{"room_id":"abcdef1234"}', content_type="application/json")
        else:
            route.fulfill(status=404)

    page.route("https://interpreter.test/**", respond)
    page.add_init_script("""
        window.WebSocket = class {
          constructor() { setTimeout(() => this.onopen?.(), 0); }
          send() {}
          close() { this.onclose?.(); }
        };
    """)
    page.goto("https://interpreter.test/interpreter/", wait_until="domcontentloaded")
    page.locator("#createBtn").click()
    page.locator("#micBar:not(.hidden)").wait_for()

    for i in range(20):
        page.evaluate("""i => addUtterance({
            sequence: i + 1,
            speaker_number: i % 2 + 1,
            speaker_language: 'tr',
            original_text: `Konuşma parçası ${i}`,
            translations: {en: `Translated segment ${i}`},
        })""", i)

    at_bottom = page.evaluate("""() => {
        const s = document.scrollingElement;
        const last = document.querySelector('.bubble:last-child').getBoundingClientRect();
        const mic = document.querySelector('#micBar').getBoundingClientRect();
        return s.scrollTop > 0 && s.scrollHeight - s.scrollTop - s.clientHeight < 2
            && last.bottom <= mic.top && s.scrollWidth <= window.innerWidth;
    }""")
    assert at_bottom, page.evaluate("""() => {
        const s = document.scrollingElement;
        const last = document.querySelector('.bubble:last-child').getBoundingClientRect();
        const mic = document.querySelector('#micBar').getBoundingClientRect();
        return {top: s.scrollTop, height: s.scrollHeight, client: s.clientHeight,
                lastBottom: last.bottom, micTop: mic.top};
    }""")
    assert page.locator(".bubble-speaker").last.inner_text() == "#20 · Speaker 2"

    page.evaluate("window.scrollTo(0, 0)")
    page.evaluate("""() => addUtterance({
        speaker_language: 'tr', original_text: 'Another line',
        translations: {en: 'Another translation'},
    })""")
    assert page.evaluate("window.scrollY") == 0
