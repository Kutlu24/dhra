"""Usage limits for a shared, multi-user installation. They protect the disk,
the shared language models and the mail sender from one user (or a crowd of
new accounts) using everything up. Active whenever accounts are enabled.

Every number can be changed by environment; 0 switches that limit off.

  DHRA_LIMIT_LLM_PER_HOUR          model requests per user and hour
  DHRA_LIMIT_LLM_PER_DAY           model requests per user and day
  DHRA_LIMIT_LLM_PER_DAY_TOTAL     ... for the whole installation
  DHRA_LIMIT_LLM_INPUT_CHARS       length of what one request sends to a model
  DHRA_LIMIT_SPEECH_PER_DAY        interpreter utterances and read-aloud calls per user and day
  DHRA_LIMIT_SPEECH_PER_DAY_TOTAL  ... for the whole installation
  DHRA_LIMIT_CHECKS_PER_DAY        "check now" runs (event and literature watch) per user and day
  DHRA_LIMIT_STORAGE_MB            uploaded files per user
  DHRA_LIMIT_TEXT_MB               extracted text, notes and history per user (search slows down as it grows)
  DHRA_LIMIT_SOURCES               sources per user
  DHRA_LIMIT_FREE_DISK_MB          nobody may add data once the disk has less free space than this
  DHRA_LIMIT_NEW_ACCOUNTS_PER_DAY  new accounts, whole installation
  DHRA_LIMIT_MAILS_PER_DAY         mails sent, whole installation
  DHRA_LIMIT_EXEMPT_EMAILS         comma-separated verified addresses without the per-user limits

Days are UTC days. Per-user numbers are free again for an account that is
deleted and created anew; the installation-wide totals are not.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import datetime, timezone
from pathlib import Path

from dhra.llm import LLMClient, LLMConfig, LLMError
from dhra.repo import DHRARepo
from dhra.web.security import AttemptLimiter

log = logging.getLogger(__name__)
MB = 1024 * 1024


@dataclass(frozen=True)
class Limits:
    llm_per_hour: int = 30
    llm_per_day: int = 100
    llm_per_day_total: int = 3000
    llm_input_chars: int = 120_000
    speech_per_day: int = 600
    speech_per_day_total: int = 5000
    checks_per_day: int = 20
    storage_mb: int = 200
    text_mb: int = 20
    sources: int = 500
    free_disk_mb: int = 5000
    new_accounts_per_day: int = 200
    mails_per_day: int = 500
    exempt_emails: frozenset[str] = frozenset()

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "Limits":
        env = os.environ if environ is None else environ
        values: dict = {}
        for f in fields(cls):
            if f.name == "exempt_emails":
                continue
            raw = env.get(f"DHRA_LIMIT_{f.name.upper()}", "").strip()
            if raw:
                if not raw.isdigit():  # a typo must not silently mean "no limit" or the default
                    raise ValueError(f"DHRA_LIMIT_{f.name.upper()} must be a whole number (0 = no limit), not {raw!r}")
                values[f.name] = int(raw)
        exempt = env.get("DHRA_LIMIT_EXEMPT_EMAILS", "")
        return cls(exempt_emails=frozenset(e.strip().lower() for e in exempt.split(",") if e.strip()), **values)


class Ledger:
    """Today's counts, kept in a small file so that a restart does not reset them."""

    def __init__(self, path: Path, *, today: Callable[[], str] = lambda: datetime.now(timezone.utc).date().isoformat()):
        self.path, self._today = Path(path), today
        self._lock = threading.Lock()
        self._day, self._counts = "", {}
        try:
            data = json.loads(self.path.read_text())
            self._day, self._counts = data["day"], data["counts"]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError):
            log.warning("usage file %s unreadable, counting from zero", self.path)

    def _roll(self) -> None:
        if self._day != self._today():
            self._day, self._counts = self._today(), {}

    def _save(self) -> None:
        tmp = self.path.with_name(self.path.name + ".tmp")
        try:
            tmp.write_text(json.dumps({"day": self._day, "counts": self._counts}))
            os.replace(tmp, self.path)
        except OSError as exc:  # the counts stay correct in memory
            log.warning("could not save usage counts: %s", type(exc).__name__)

    def take(self, kind: str, who: str | None, *, per_user: int = 0, total: int = 0) -> str | None:
        """Counts one use unless a limit is reached. Returns None (counted),
        "user" or "total" (refused, nothing counted)."""
        with self._lock:
            self._roll()
            bucket = self._counts.setdefault(kind, {})
            if total and bucket.get("*", 0) >= total:
                return "total"
            if who is not None and per_user and bucket.get(who, 0) >= per_user:
                return "user"
            bucket["*"] = bucket.get("*", 0) + 1
            if who is not None:
                bucket[who] = bucket.get(who, 0) + 1
            self._save()
            return None

    def used(self, kind: str, who: str = "*") -> int:
        with self._lock:
            self._roll()
            return self._counts.get(kind, {}).get(who, 0)

    def forget(self, who: str) -> None:
        with self._lock:
            for bucket in self._counts.values():
                bucket.pop(who, None)
            self._save()


@dataclass(frozen=True)
class Refusal:
    key: str  # translation key
    limit: int


class Usage:
    def __init__(self, limits: Limits, ledger: Ledger):
        self.limits, self.ledger = limits, ledger
        self._hourly = AttemptLimiter(limits.llm_per_hour, 60 * 60) if limits.llm_per_hour else None
        self._hour_lock = threading.Lock()

    # --- model requests and other counted actions ---------------------------

    def llm(self, who: str, exempt: bool, *, characters: int = 0, count: bool = True) -> Refusal | None:
        lim = self.limits
        if lim.llm_input_chars and characters > lim.llm_input_chars:
            return Refusal("limit.input_too_long", lim.llm_input_chars)
        with self._hour_lock:
            if not exempt and self._hourly is not None and self._hourly.blocked(who):
                return Refusal("limit.llm_hour", lim.llm_per_hour)
            per_user = 0 if exempt else lim.llm_per_day
            if count:
                reached = self.ledger.take("llm", who, per_user=per_user, total=lim.llm_per_day_total)
                if reached is None and not exempt and self._hourly is not None:
                    self._hourly.record(who)
            elif lim.llm_per_day_total and self.ledger.used("llm") >= lim.llm_per_day_total:
                reached = "total"
            else:
                reached = "user" if per_user and self.ledger.used("llm", who) >= per_user else None
        if reached == "user":
            return Refusal("limit.llm_day", lim.llm_per_day)
        return Refusal("limit.total", lim.llm_per_day_total) if reached else None

    def counted(self, kind: str, who: str, exempt: bool) -> Refusal | None:
        """`kind` is "speech" or "checks"."""
        per_user, total = {
            "speech": (self.limits.speech_per_day, self.limits.speech_per_day_total),
            "checks": (self.limits.checks_per_day, 0),
        }[kind]
        reached = self.ledger.take(kind, who, per_user=0 if exempt else per_user, total=total)
        if reached == "user":
            return Refusal(f"limit.{kind}", per_user)
        return Refusal("limit.total", total) if reached else None

    def installation(self, kind: str) -> bool:
        """"accounts" or "mail": True if one more is allowed (and counts it)."""
        total = {"accounts": self.limits.new_accounts_per_day, "mail": self.limits.mails_per_day}[kind]
        return self.ledger.take(kind, None, total=total) is None

    # --- stored data ---------------------------------------------------------

    @staticmethod
    def stored(repo: DHRARepo) -> tuple[int, int]:
        """(bytes of uploaded files, bytes of the event log)."""
        files = sum(p.stat().st_size for p in repo.blobs.root.glob("*/*") if p.is_file())
        return files, repo.events.path.stat().st_size

    def room(self, repo: DHRARepo, exempt: bool, *, new_files: int = 0, new_text: int = 0, new_source: bool = False) -> Refusal | None:
        """Whether this store may take that much more. With nothing new it
        asks whether a store that is already full may be written to at all."""
        lim = self.limits
        if lim.free_disk_mb and shutil.disk_usage(repo.root).free - new_files - new_text < lim.free_disk_mb * MB:
            return Refusal("limit.disk", lim.free_disk_mb)
        if exempt:
            return None
        files, text = self.stored(repo)

        def over(used: int, new: int, mb: int) -> bool:
            return bool(mb) and (used + new > mb * MB if new else used >= mb * MB)

        if over(files, new_files, lim.storage_mb):
            return Refusal("limit.storage", lim.storage_mb)
        if over(text, new_text, lim.text_mb):
            return Refusal("limit.text", lim.text_mb)
        if new_source and lim.sources and sum(e["type"] == "item.acquired" for e in repo.events.read_all()) >= lim.sources:
            return Refusal("limit.sources", lim.sources)
        return None


class LimitReached(LLMError):
    """An LLMError so that every caller already degrades the way it does for
    an unavailable model."""


class LimitedLLMClient(LLMClient):
    """Asks before every single model call, however many one page makes."""

    def __init__(self, config: LLMConfig, ask: Callable[[int], str | None]):
        super().__init__(config)
        self._ask = ask

    def complete(self, messages: list[dict], **kwargs) -> str:
        refusal = self._ask(sum(len(str(m.get("content", ""))) for m in messages))
        if refusal is not None:
            raise LimitReached(refusal)
        return super().complete(messages, **kwargs)
