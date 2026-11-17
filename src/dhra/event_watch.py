"""Conference / workshop / CFP watch -- scans public RSS/Atom feeds for
events matching saved keywords and produces a periodic report.

Same shape and same honesty rules as `dhra.literature_watch`:

* `PermissionClass.READ`: only public announcement metadata (title, summary,
  link, dates) is surfaced; nothing is ingested into the corpus.
* No scheduler/daemon inside DHRA (see `dhra.monitoring`). `check_events`
  and `build_report` run when the researcher asks, or from the
  researcher's own cron (`dhra events report --out ...`).
* Everything is an event in the log (feeds, keywords, candidates, reports),
  reversible and auditable.

Why feeds, not scraping: WikiCFP's search page is a loose word match and
returns nothing for much humanities vocabulary ("ottoman" -> 0 hits, verified
2026-11-17), while its per-category RSS and H-Soz-Kult's Atom feed are
structured and stable. Feed URLs are an operator decision (CLI), not a web
form: a multi-user server must not fetch arbitrary URLs a user types in
(SSRF), and `fetch_feed` additionally refuses non-http(s) and private/loopback
targets.

Dates are extracted best-effort from free text (English "Jun 22, 2027",
German "19.11.2026"); when none can be read the field is None -- never
guessed -- and the item is listed under "date not stated" in the report.
"""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlparse

import requests

from dhra.repo import DHRARepo
from dhra.ulid import new_ulid

USER_AGENT = "DHRA/0.0.1 (Digital Humanities Research Assistant; event watch)"
MAX_FEED_BYTES = 2_000_000

# (label, url) -- verified reachable 2026-11-17. Removable like any feed.
DEFAULT_FEEDS: tuple[tuple[str, str], ...] = (
    ("WikiCFP: history", "http://www.wikicfp.com/cfp/rss?cat=history"),
    ("H-Soz-Kult Termine", "https://www.hsozkult.de/event/rss"),
)


class EventWatchError(Exception):
    pass


@dataclass(frozen=True)
class Feed:
    url: str
    label: str
    default: bool


@dataclass(frozen=True)
class EventKeyword:
    keyword_id: str
    text: str
    actor: str
    created_ts: str


@dataclass(frozen=True)
class EventCandidate:
    event_id: str
    feed_url: str
    feed_label: str
    title: str
    summary: str
    link: str | None
    event_date: str | None  # ISO, start of the event if a date could be read
    deadline: str | None  # ISO, submission deadline if one could be read
    matched_keywords: tuple[str, ...]
    found_ts: str


# --- feeds ---------------------------------------------------------------------


def check_feed_url(url: str, *, resolve: bool = True) -> None:
    """Refuses anything that is not a public http(s) URL."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise EventWatchError(f"feed URL must be http(s): {url!r}")
    if not resolve:
        return
    try:
        infos = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise EventWatchError(f"cannot resolve {parsed.hostname!r}: {exc}") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            raise EventWatchError(f"feed host {parsed.hostname!r} resolves to a non-public address")


def add_feed(repo: DHRARepo, *, url: str, label: str, actor: str, task: str | None = None) -> None:
    check_feed_url(url, resolve=False)
    repo.events.append("event_feed.added", url=url, label=label, actor=actor, task=task)


def remove_feed(repo: DHRARepo, url: str, *, actor: str, task: str | None = None) -> None:
    repo.events.append("event_feed.removed", url=url, actor=actor, task=task)


def list_feeds(repo: DHRARepo) -> list[Feed]:
    feeds: dict[str, Feed] = {url: Feed(url=url, label=label, default=True) for label, url in DEFAULT_FEEDS}
    for event in repo.events.read_all():
        if event["type"] == "event_feed.added":
            feeds[event["url"]] = Feed(url=event["url"], label=event["label"], default=False)
        elif event["type"] == "event_feed.removed":
            feeds.pop(event["url"], None)
    return list(feeds.values())


# --- keywords ------------------------------------------------------------------


def add_keyword(repo: DHRARepo, *, text: str, actor: str, task: str | None = None) -> str:
    text = text.strip()
    if not text:
        raise EventWatchError("empty keyword")
    keyword_id = new_ulid()
    repo.events.append("event_keyword.added", keyword_id=keyword_id, text=text, actor=actor, task=task)
    return keyword_id


def remove_keyword(repo: DHRARepo, keyword_id: str, *, actor: str, task: str | None = None) -> None:
    repo.events.append("event_keyword.removed", keyword_id=keyword_id, actor=actor, task=task)


def list_keywords(repo: DHRARepo) -> list[EventKeyword]:
    keywords: dict[str, EventKeyword] = {}
    removed: set[str] = set()
    for event in repo.events.read_all():
        if event["type"] == "event_keyword.added":
            keywords[event["keyword_id"]] = EventKeyword(event["keyword_id"], event["text"], event["actor"], event["ts"])
        elif event["type"] == "event_keyword.removed":
            removed.add(event["keyword_id"])
    return sorted((k for i, k in keywords.items() if i not in removed), key=lambda k: k.created_ts)


# --- parsing -------------------------------------------------------------------

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}
_EN_DATE = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\.? (\d{1,2}),? (\d{4})\b")
_DE_DATE = re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b")
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_DEADLINE_CUE = re.compile(
    r"(deadline|due|submissions?|abstracts?|bewerbungsschluss|einreichungsfrist|einsendeschluss|proposals?)"
    r"[^.\d]{0,40}$",
    re.IGNORECASE,
)


def _dates_in(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for rx, build in (
        (_EN_DATE, lambda m: (int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2)))),
        (_DE_DATE, lambda m: (int(m.group(3)), int(m.group(2)), int(m.group(1)))),
        (_ISO_DATE, lambda m: (int(m.group(1)), int(m.group(2)), int(m.group(3)))),
    ):
        for m in rx.finditer(text):
            try:
                found.append((m.start(), date(*build(m)).isoformat()))
            except ValueError:
                continue  # e.g. 31.02.2027 -- not a date, so not guessed
    return sorted(found)


def extract_dates(text: str) -> tuple[str | None, str | None]:
    """(event_date, deadline). A date preceded by a deadline cue is the
    deadline; the first remaining date is the event date."""
    event_date = deadline = None
    for pos, iso in _dates_in(text):
        if _DEADLINE_CUE.search(text[max(0, pos - 45):pos]):
            deadline = deadline or iso
        else:
            event_date = event_date or iso
    return event_date, deadline


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el: ET.Element | None) -> str:
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def parse_feed(xml_bytes: bytes) -> list[dict]:
    """RSS 2.0 items and Atom entries -> {guid, title, summary, link}."""
    # stdlib ElementTree expands internal entities (billion laughs); real
    # feeds never need a DTD, so any declaration anywhere is refused.
    low = xml_bytes.lower()
    if b"<!doctype" in low or b"<!entity" in low:
        raise EventWatchError("feed contains a DTD/entity declaration; refusing to parse")
    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError as exc:
        raise EventWatchError(f"feed is not valid XML: {exc}") from exc
    items = []
    for node in root.iter():
        if _local(node.tag) not in ("item", "entry"):
            continue
        fields: dict[str, str] = {}
        link = None
        for child in node:
            name = _local(child.tag)
            if name == "link":
                link = link or child.get("href") or _text(child)
            elif name in ("title", "guid", "id"):
                fields[name if name != "id" else "guid"] = _text(child)
            elif name in ("description", "summary", "content") and name not in fields:
                fields[name] = _text(child)
        title = fields.get("title", "")
        summary = fields.get("description") or fields.get("summary") or fields.get("content") or ""
        guid = fields.get("guid") or link or title
        if title and guid:
            items.append({"guid": guid, "title": title, "summary": summary, "link": link})
    return items


def fetch_feed(
    feed: Feed,
    *,
    session: requests.Session | None = None,
    timeout: float = 20.0,
    resolve: bool | None = None,
) -> list[dict]:
    """`resolve` (default: True unless a test session is injected) controls
    the DNS-based public-address check; redirects are followed by hand so
    every hop is checked, not just the first URL."""
    resolve = (session is None) if resolve is None else resolve
    session = session or requests.Session()
    url = feed.url
    try:
        for _ in range(4):
            check_feed_url(url, resolve=resolve)
            resp = session.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, allow_redirects=False)
            if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("Location"):
                url = urljoin(url, resp.headers["Location"])
                continue
            resp.raise_for_status()
            content = resp.content
            break
        else:
            raise EventWatchError(f"{feed.label}: too many redirects")
    except requests.exceptions.RequestException as exc:
        raise EventWatchError(f"{feed.label}: request failed: {exc}") from exc
    if len(content) > MAX_FEED_BYTES:
        raise EventWatchError(f"{feed.label}: feed larger than {MAX_FEED_BYTES} bytes")
    return parse_feed(content)


def _event_id(feed_url: str, guid: str) -> str:
    return hashlib.sha1(f"{feed_url}\n{guid}".encode()).hexdigest()[:16]


def _matching_keywords(text: str, keywords: list[EventKeyword]) -> tuple[str, ...]:
    low = text.lower()
    return tuple(k.text for k in keywords if k.text.lower() in low)


# --- checking ------------------------------------------------------------------


def check_events(
    repo: DHRARepo,
    *,
    session: requests.Session | None = None,
    timeout: float = 20.0,
    task: str | None = None,
) -> tuple[list[EventCandidate], list[str]]:
    """Fetches every feed; returns (new candidates, per-feed error strings).
    One dead feed must not hide the others, so errors are collected, not
    raised -- unless every feed failed."""
    feeds = list_feeds(repo)
    if not feeds:
        return [], []
    keywords = list_keywords(repo)
    seen = {e["event_id"] for e in repo.events.read_all() if e["type"] == "event_candidate.found"}
    new: list[EventCandidate] = []
    errors: list[str] = []
    for feed in feeds:
        try:
            items = fetch_feed(feed, session=session, timeout=timeout)
        except EventWatchError as exc:
            errors.append(str(exc))
            continue
        for item in items:
            event_id = _event_id(feed.url, item["guid"])
            if event_id in seen:
                continue
            haystack = f"{item['title']} {item['summary']}"
            matched = _matching_keywords(haystack, keywords)
            if keywords and not matched:
                continue
            event_date, deadline = extract_dates(item["summary"] or item["title"])
            ev = repo.events.append(
                "event_candidate.found",
                event_id=event_id,
                feed_url=feed.url,
                feed_label=feed.label,
                title=item["title"],
                summary=item["summary"][:1500],
                link=item["link"],
                event_date=event_date,
                deadline=deadline,
                matched_keywords=list(matched),
                task=task,
            )
            seen.add(event_id)
            new.append(_candidate_from_event(ev))
    if errors and len(errors) == len(feeds):
        raise EventWatchError("; ".join(errors))
    return new, errors


def _candidate_from_event(e: dict) -> EventCandidate:
    return EventCandidate(
        event_id=e["event_id"],
        feed_url=e["feed_url"],
        feed_label=e["feed_label"],
        title=e["title"],
        summary=e.get("summary", ""),
        link=e.get("link"),
        event_date=e.get("event_date"),
        deadline=e.get("deadline"),
        matched_keywords=tuple(e.get("matched_keywords") or ()),
        found_ts=e["ts"],
    )


def _dismissed_ids(repo: DHRARepo) -> set[str]:
    out: set[str] = set()
    for e in repo.events.read_all():
        if e["type"] == "event_candidate.dismissed":
            out.add(e["event_id"])
        elif e["type"] == "event_candidate.restored":
            out.discard(e["event_id"])
    return out


def list_event_candidates(repo: DHRARepo, *, include_dismissed: bool = False) -> list[EventCandidate]:
    found = {e["event_id"]: _candidate_from_event(e) for e in repo.events.read_all() if e["type"] == "event_candidate.found"}
    results = list(found.values())
    dismissed = _dismissed_ids(repo)
    if not include_dismissed:
        results = [c for c in results if c.event_id not in dismissed]
    return sorted(results, key=lambda c: c.found_ts, reverse=True)


def dismiss_event(repo: DHRARepo, event_id: str, *, actor: str, task: str | None = None) -> None:
    repo.events.append("event_candidate.dismissed", event_id=event_id, actor=actor, task=task)


def restore_event(repo: DHRARepo, event_id: str, *, actor: str, task: str | None = None) -> None:
    repo.events.append("event_candidate.restored", event_id=event_id, actor=actor, task=task)


# --- report --------------------------------------------------------------------


def last_report_ts(repo: DHRARepo) -> str | None:
    ts = None
    for e in repo.events.read_all():
        if e["type"] == "event_report.generated":
            ts = e["ts"]
    return ts


def build_report(
    repo: DHRARepo,
    *,
    today: date | None = None,
    horizon_days: int = 90,
    since_last: bool = True,
    mark_generated: bool = True,
    actor: str = "report",
) -> str:
    """Markdown digest. Sections: deadlines in the next `horizon_days`
    (sorted, soonest first), then everything new since the previous
    report. Past deadlines and past events are left out; items with no
    readable date are listed separately rather than silently dropped."""
    today = today or datetime.now(timezone.utc).date()
    horizon = today + timedelta(days=horizon_days)
    prev = last_report_ts(repo) if since_last else None
    candidates = list_event_candidates(repo)

    def upcoming(c: EventCandidate) -> bool:
        ref = c.deadline or c.event_date
        return ref is not None and today.isoformat() <= ref

    deadlines = sorted(
        (c for c in candidates if c.deadline and today.isoformat() <= c.deadline <= horizon.isoformat()),
        key=lambda c: c.deadline,
    )
    new = [c for c in candidates if prev is None or c.found_ts > prev]
    new_dated = sorted((c for c in new if upcoming(c)), key=lambda c: c.deadline or c.event_date)
    new_undated = [c for c in new if c.deadline is None and c.event_date is None]

    def line(c: EventCandidate) -> str:
        bits = []
        if c.deadline:
            bits.append(f"deadline {c.deadline}")
        if c.event_date:
            bits.append(f"event {c.event_date}")
        if c.matched_keywords:
            bits.append("matched: " + ", ".join(c.matched_keywords))
        bits.append(c.feed_label)
        head = f"[{c.title}]({c.link})" if c.link else c.title
        return f"- **{head}** -- " + "; ".join(bits)

    out = [f"# DHRA event report -- {today.isoformat()}", ""]
    out.append(f"Since last report: {prev[:10] if prev else 'never (first report)'}. "
               f"Keywords: {', '.join(k.text for k in list_keywords(repo)) or '(none -- all feed items)'}.")
    out += ["", f"## Deadlines in the next {horizon_days} days ({len(deadlines)})", ""]
    out += [line(c) for c in deadlines] or ["_none_"]
    out += ["", f"## New since last report, dated ({len(new_dated)})", ""]
    out += [line(c) for c in new_dated] or ["_none_"]
    out += ["", f"## New, date not stated ({len(new_undated)})", ""]
    out += [line(c) for c in new_undated] or ["_none_"]
    out.append("")
    report = "\n".join(out)
    if mark_generated:
        repo.events.append(
            "event_report.generated", actor=actor,
            deadline_count=len(deadlines), new_count=len(new),
        )
    return report
