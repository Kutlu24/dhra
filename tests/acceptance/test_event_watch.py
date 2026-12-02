"""dhra.event_watch -- conference/workshop/CFP feed watch + report.
No real network: a fake session returns the real feed shapes (WikiCFP RSS
and H-Soz-Kult Atom, both fetched live 2026-11-17 before writing)."""

from __future__ import annotations

from datetime import date

import pytest
import requests
from fastapi.testclient import TestClient

from dhra import event_watch as ew
from dhra.repo import DHRARepo
from dhra.web.app import build_app

RSS = b"""<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel><title>CFPs on History</title>
<item><title>HistoCrypt 2027 : International Conference on Historical Cryptology 2027</title>
<link>http://www.wikicfp.com/cfp/servlet/event.showcfp?eventid=204140</link>
<description>Historical Cryptology [Stockholm, Sweden] [Jun 22, 2027 - Jun 23, 2027]</description>
<guid isPermaLink="false">cfp-1@wikicfp.com</guid></item>
<item><title>Darkness 2027 : Call for Abstracts</title><link>http://x.example/2</link>
<description>Call for Abstracts on Darkness</description><guid>cfp-2@wikicfp.com</guid></item></channel></rss>"""

ATOM = """<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><title>H-Soz-Kult</title>
<entry><title type="html"><![CDATA[CFP: Digital History und Archive]]></title>
<summary type="html"><![CDATA[Bern, 12.03.2027, Bewerbungsschluss: 31.01.2027 CfP: Colloquium]]></summary>
<link rel="alternate" type="text/html" href="https://www.hsozkult.de/event/id/event-1"/>
<id>https://www.hsozkult.de/event/id/event-1</id></entry></feed>""".encode()


class _Resp:
    def __init__(self, content, status=200, headers=None):
        self.content, self.status_code, self.headers = content, status, headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.exceptions.HTTPError(str(self.status_code))


class _Session:
    def __init__(self, by_url):
        self.by_url, self.calls = by_url, []

    def get(self, url, **kw):
        self.calls.append(url)
        r = self.by_url[url]
        if isinstance(r, Exception):
            raise r
        return r


# the shapes of CLARIN's calendar (fetched live 2026-11-30): folded lines, escaped text, no URL
ICS = "\r\n".join([
    "BEGIN:VCALENDAR", "VERSION:2.0",
    "BEGIN:VTIMEZONE", "TZID:Europe/Amsterdam", "BEGIN:STANDARD", "DTSTART:19701025T030000", "END:STANDARD", "END:VTIMEZONE",
    "BEGIN:VEVENT", "UID:a1", 'DTSTART;TZID="Europe/Amsterdam":20270114T100000',
    "SUMMARY:CLARIN Café | Computational Literary Studies\\, a", " n introduction",
    "DESCRIPTION:Digital humani", " ties\\nRegistration deadline: 01.12.2020",
    "BEGIN:VALARM", "DESCRIPTION:reminder", "END:VALARM", "END:VEVENT",
    "BEGIN:VEVENT", "UID:a2", "DTSTART;VALUE=DATE:20270301", "SUMMARY:Open Hour", "URL:javascript:alert(1)", "END:VEVENT",
    "BEGIN:VEVENT", "UID:a3", "DTSTART:20270302T090000Z", "SUMMARY:Called off", "STATUS:CANCELLED", "END:VEVENT",
    "END:VCALENDAR", "",
]).encode()


FEED_A, FEED_B = ew.DEFAULT_FEEDS[0][1], ew.DEFAULT_FEEDS[1][1]


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "store")


def _session():
    return _Session({FEED_A: _Resp(RSS), FEED_B: _Resp(ATOM)})


def test_date_extraction_en_de_and_deadline_cue():
    assert ew.extract_dates("[Jun 22, 2027 - Jun 23, 2027]") == ("2027-06-22", None)
    assert ew.extract_dates("Bern, 12.03.2027, Bewerbungsschluss: 31.01.2027") == ("2027-03-12", "2027-01-31")
    assert ew.extract_dates("Abstract deadline: Mar 1, 2027; conference Jun 5, 2027") == ("2027-06-05", "2027-03-01")
    assert ew.extract_dates("31.02.2027") == (None, None)  # impossible date is not guessed
    assert ew.extract_dates("no dates here") == (None, None)


def test_check_without_keywords_lists_all_and_dedups(repo):
    new, errors = ew.check_events(repo, session=_session())
    assert errors == [] and len(new) == 3
    again, _ = ew.check_events(repo, session=_session())
    assert again == []


def test_keyword_filters_and_records_match(repo):
    ew.add_keyword(repo, text="digital history", actor="t")
    new, _ = ew.check_events(repo, session=_session())
    assert [c.title for c in new] == ["CFP: Digital History und Archive"]
    assert new[0].matched_keywords == ("digital history",)
    assert (new[0].event_date, new[0].deadline) == ("2027-03-12", "2027-01-31")


def test_one_dead_feed_does_not_hide_the_others_but_all_dead_raises(repo):
    s = _Session({FEED_A: requests.exceptions.ConnectionError("down"), FEED_B: _Resp(ATOM)})
    new, errors = ew.check_events(repo, session=s)
    assert len(new) == 1 and len(errors) == 1
    dead = _Session({FEED_A: _Resp(b"", 500), FEED_B: _Resp(b"", 500)})
    with pytest.raises(ew.EventWatchError):
        ew.check_events(repo, session=dead)


def test_feed_management_defaults_removable_and_url_validated(repo):
    assert len(ew.list_feeds(repo)) == 2
    ew.remove_feed(repo, FEED_A, actor="t")
    assert [f.url for f in ew.list_feeds(repo)] == [FEED_B]
    ew.add_feed(repo, url="https://example.org/feed.xml", label="X", actor="t")
    assert len(ew.list_feeds(repo)) == 2
    with pytest.raises(ew.EventWatchError):
        ew.add_feed(repo, url="file:///etc/passwd", label="bad", actor="t")


@pytest.mark.parametrize("url", ["http://127.0.0.1/x", "http://localhost/x", "http://10.0.0.5/x", "http://[::1]/x", "http://169.254.169.254/"])
def test_private_targets_refused(url):
    with pytest.raises(ew.EventWatchError):
        ew.check_feed_url(url)


def test_redirect_to_private_address_is_refused(repo):
    s = _Session({FEED_A: _Resp(b"", 302, {"Location": "http://127.0.0.1/secret"})})
    with pytest.raises(ew.EventWatchError):
        ew.fetch_feed(ew.Feed(FEED_A, "A", True), session=s, resolve=False)
    assert s.calls == [FEED_A]  # never requested the private target


def test_dtd_entities_refused():
    bomb = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaa">]><rss><channel><item><title>&a;</title></item></channel></rss>'
    with pytest.raises(ew.EventWatchError):
        ew.parse_feed(bomb)


def test_report_sections_and_since_last(repo):
    ew.check_events(repo, session=_session())
    r1 = ew.build_report(repo, today=date(2026, 11, 17))
    assert "Deadlines in the next 90 days (1)" in r1 and "2027-01-31" in r1
    assert "date not stated (1)" in r1  # Darkness has no date: listed, not dropped
    r2 = ew.build_report(repo, today=date(2026, 11, 17))
    assert "New since last report, dated (0)" in r2 and "Deadlines in the next 90 days (1)" in r2
    r3 = ew.build_report(repo, today=date(2026, 11, 17), since_last=False, mark_generated=False)
    assert "New since last report, dated (2)" in r3


def test_past_deadlines_excluded_and_dismissed_hidden(repo):
    ew.check_events(repo, session=_session())
    assert "Deadlines in the next 90 days (0)" in ew.build_report(repo, today=date(2027, 2, 1), mark_generated=False)
    for c in ew.list_event_candidates(repo):
        ew.dismiss_event(repo, c.event_id, actor="t")
    assert ew.list_event_candidates(repo) == []
    assert len(ew.list_event_candidates(repo, include_dismissed=True)) == 3


def test_web_page_keywords_check_report(repo, monkeypatch):
    client = TestClient(build_app(repo))
    client.post("/events/keywords", data={"text": "digital history"})
    s = _session()
    real_fetch = ew.fetch_feed
    monkeypatch.setattr(ew, "fetch_feed", lambda feed, **kw: real_fetch(feed, session=s, resolve=False))
    assert client.post("/events/check", follow_redirects=False).status_code == 303
    page = client.get("/events")
    assert "Digital History und Archive" in page.text and "2027-01-31" in page.text
    assert "HistoCrypt" not in page.text
    rep = client.get("/events/report.md")
    assert rep.headers["content-type"].startswith("text/markdown") and "Digital History" in rep.text
    assert ew.last_report_ts(repo) is None  # web preview never marks a report


def test_javascript_link_dropped():
    xml = b'<rss><channel><item><title>T</title><link>javascript:alert(1)</link><description>d</description></item></channel></rss>'
    assert ew.parse_feed(xml)[0]["link"] is None


@pytest.mark.parametrize("link", ["http:relative", "https://user@evil.example/x", "https://evil.example\nscript", "http://[bad"])
def test_malformed_feed_link_dropped(link):
    assert ew._safe_link(link) is None


def test_dtd_refused_even_with_comment_padding_or_utf16():
    pad = b"<?xml version='1.0'?>" + b"<!-- " + b"x" * 9000 + b" -->" + b"<!DOCTYPE r [<!ENTITY a 'b'>]><rss/>"
    with pytest.raises(ew.EventWatchError):
        ew.parse_feed(pad)
    u16 = '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE r [<!ENTITY a "b">]><rss/>'.encode("utf-16")
    with pytest.raises(ew.EventWatchError):
        ew.parse_feed(u16)


def test_oversize_feed_refused(repo):
    class Big(_Resp):
        def iter_content(self, n):
            for _ in range(100):
                yield b"x" * 100_000

    s = _Session({FEED_A: Big(b"")})
    with pytest.raises(ew.EventWatchError):
        ew.fetch_feed(ew.Feed(FEED_A, "A", True), session=s, resolve=False)


def test_public_ip_pinned_and_private_resolution_refused(monkeypatch):
    import socket
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("10.0.0.1", 80))])
    with pytest.raises(ew.EventWatchError):
        ew._public_ip("evil.example", 80)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 80))])
    assert ew._public_ip("ok.example", 80) == "93.184.216.34"


def test_ics_parsing():
    first, second = ew.parse_ics(ICS)  # the cancelled entry is left out
    assert first["title"] == "CLARIN Café | Computational Literary Studies, an introduction"
    assert first["summary"] == "Digital humanities\nRegistration deadline: 01.12.2020"  # not the alarm's text
    assert first["event_date"] == "2027-01-14" and first["link"] is None
    assert second["event_date"] == "2027-03-01" and second["link"] is None  # javascript: URL dropped


def test_truncated_ics_is_an_error():
    with pytest.raises(ew.EventWatchError):
        ew.parse_ics(ICS[: ICS.index(b"UID:a2")])


def test_calendar_dates_come_from_dtstart_not_from_the_text(repo):
    url = "https://www.clarin.eu/events.ics"
    ew.add_feed(repo, url=url, label="CLARIN events", actor="t")
    ew.add_keyword(repo, text="digital humanities", actor="t")
    session = _Session({FEED_A: _Resp(RSS), FEED_B: _Resp(ATOM), url: _Resp(b"\xef\xbb\xbf" + ICS)})
    new, errors = ew.check_events(repo, session=session)
    assert errors == []
    (event,) = [c for c in new if c.feed_url == url]
    assert (event.event_date, event.deadline) == ("2027-01-14", None)
    report = ew.build_report(repo, today=date(2026, 11, 30))
    assert "Computational Literary Studies" in report and "event 2027-01-14" in report
    assert ew.check_events(repo, session=session)[0] == []  # nothing is recorded twice


def test_ics_text_escapes():
    bs = chr(92)  # an escaped backslash followed by "n" is not a line break
    assert ew._ics_text(f"a{bs}, b{bs}; c{bs}{bs}n d{bs}ne") == f"a, b; c{bs}n d{chr(10)}e"
