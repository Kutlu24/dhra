"""Sending the event and literature report somewhere the researcher reads it:
their own proven e-mail address (web), or a Telegram chat the operator set up
(command line, for cron)."""

from __future__ import annotations

import os

import requests

from dhra.event_watch import build_report
from dhra.literature_watch import list_candidates
from dhra.repo import DHRARepo

TELEGRAM_LIMIT = 4000
MAX_PUBLICATIONS = 40


class DeliveryError(Exception):
    pass


def full_report(repo: DHRARepo, *, mark_generated: bool = True) -> str:
    report = build_report(repo, mark_generated=mark_generated)
    works = sorted(list_candidates(repo), key=lambda c: c.found_ts, reverse=True)[:MAX_PUBLICATIONS]
    if works:
        report += "\n## Publications from your literature watch (newest finds)\n\n" + "\n".join(
            f"- {c.title} ({c.publication_date or 'date unknown'}) {c.link or ''}".rstrip() for c in works) + "\n"
    return report


def send_telegram(text: str, *, environ: dict[str, str] | None = None, session: requests.Session | None = None) -> None:
    env = os.environ if environ is None else environ
    token, chat = env.get("DHRA_TELEGRAM_BOT_TOKEN", ""), env.get("DHRA_TELEGRAM_CHAT_ID", "")
    if not token or not chat:
        raise DeliveryError("Set DHRA_TELEGRAM_BOT_TOKEN and DHRA_TELEGRAM_CHAT_ID.")
    session = session or requests.Session()
    parts, current = [], ""
    for line in text.splitlines():
        line = line[:TELEGRAM_LIMIT]
        if current and len(current) + len(line) + 1 > TELEGRAM_LIMIT:
            parts.append(current)
            current = ""
        current += line + "\n"
    for part in [*parts, current]:
        try:
            session.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30,
                         json={"chat_id": chat, "text": part, "disable_web_page_preview": True}).raise_for_status()
        except requests.exceptions.RequestException as exc:
            # the exception text contains the address, and the address contains the token
            raise DeliveryError(f"Telegram refused the message ({type(exc).__name__}).") from None
