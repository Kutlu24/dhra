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
  DHRA_LIMIT_NEW_ACCOUNTS_PER_DAY  accounts actually created, whole installation
  DHRA_LIMIT_SIGNUP_MAILS_PER_DAY  sign-up requests by e-mail, whole installation
  DHRA_LIMIT_SIGNUP_MAILS_PER_IP_PER_DAY   ... from one network address
                                   (mails about existing accounts, such as password reset, have no daily budget that
                                   strangers could use up; they are only limited per hour and address)
  DHRA_LIMIT_EXEMPT_EMAILS         comma-separated verified addresses without the per-user limits
  DHRA_LIMIT_EXEMPT_USERS          the same by account id, for accounts without an address

Tiers and flexibility. An account is in the "academic" tier when the operator admitted it to the institution's models
(`dhra user-tier NAME academic`), otherwise in the "student" tier. The per-user numbers above are the soft limits of the
student tier; the academic tier gets DHRA_LIMIT_ACADEMIC_PERCENT of them (default 300), the student tier
DHRA_LIMIT_STUDENT_PERCENT (default 100). Nothing is refused at the soft limit: the hard limit is the soft limit times
DHRA_LIMIT_HARD_PERCENT (default 300). Past the soft limit a request is only slowed, by DHRA_LIMIT_SLOWDOWN_SECONDS
(default 0: not slowed yet; raise it when demand grows). When all model slots are busy a request waits up to
DHRA_LIMIT_QUEUE_WAIT_SECONDS (default 20) instead of being turned away; at most DHRA_LIMIT_QUEUE_MAX_WAITING (default 8)
requests wait, and at most as many are slowed, at the same time, so waiting can never take all the server's workers. Accounts in the exempt lists have no per-user limits.

Visitors who are not signed in (possible when login is not required) are counted per network address and share a
separate budget, a tenth of each installation-wide total, so they cannot use up what signed-in users have.

Days are UTC days. Per-user numbers are free again for an account that is
deleted and created anew; the installation-wide totals are not.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import ContextManager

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
    llm_concurrent: int = 2
    llm_token_estimate_per_day: int = 500_000
    llm_token_estimate_per_day_total: int = 15_000_000
    llm_token_estimate_per_project_day: int = 1_000_000
    speech_per_day: int = 600
    speech_per_day_total: int = 5000
    checks_per_day: int = 20
    storage_mb: int = 200
    text_mb: int = 20
    sources: int = 500
    free_disk_mb: int = 5000
    new_accounts_per_day: int = 200
    signup_mails_per_day: int = 500
    signup_mails_per_ip_per_day: int = 100
    academic_percent: int = 100  # a tier's share of the per-user soft limits; the defaults a deployment gets are set in from_env
    student_percent: int = 100
    hard_percent: int = 100  # refusal comes at soft x hard_percent / 100
    slowdown_seconds: int = 0  # delay of a request past the soft limit; 0 = none
    queue_wait_seconds: int = 0  # how long a request waits for a free model slot before it is turned away
    queue_max_waiting: int = 0  # how many requests may wait at once (and, separately, be slowed at once); more are turned away
    exempt_emails: frozenset[str] = frozenset()
    exempt_users: frozenset[str] = frozenset()

    def exempts(self, user_id: str, email: str | None) -> bool:
        return user_id in self.exempt_users or email in self.exempt_emails

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> "Limits":
        env = os.environ if environ is None else environ
        values: dict = {}
        for f in fields(cls):
            if f.name.startswith("exempt_"):
                continue
            raw = env.get(f"DHRA_LIMIT_{f.name.upper()}", "").strip()
            if raw:
                if not raw.isdigit():  # a typo must not silently mean "no limit" or the default
                    raise ValueError(f"DHRA_LIMIT_{f.name.upper()} must be a whole number (0 = no limit), not {raw!r}")
                values[f.name] = int(raw)
        # what a deployment gets when nothing is set: flexible until demand shows what the GPUs carry
        for name, default in (("academic_percent", 300), ("hard_percent", 300), ("queue_wait_seconds", 20), ("queue_max_waiting", 8)):
            values.setdefault(name, default)
        exempt = env.get("DHRA_LIMIT_EXEMPT_EMAILS", "")
        users = env.get("DHRA_LIMIT_EXEMPT_USERS", "")
        return cls(exempt_users=frozenset(u.strip() for u in users.split(",") if u.strip()),
                   exempt_emails=frozenset(e.strip().lower() for e in exempt.split(",") if e.strip()), **values)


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
        return self.take_units(kind, who, 1, per_user=per_user, total=total)

    def take_units(self, kind: str, who: str | None, amount: int, *, per_user: int = 0, total: int = 0) -> str | None:
        """Atomically reserve a nonnegative amount against daily limits."""
        if amount < 0:
            raise ValueError("usage amount must be nonnegative")
        with self._lock:
            self._roll()
            bucket = self._counts.setdefault(kind, {})
            if total and bucket.get("*", 0) + amount > total:
                return "total"
            if who is not None and per_user and bucket.get(who, 0) + amount > per_user:
                return "user"
            bucket["*"] = bucket.get("*", 0) + amount
            if who is not None:
                bucket[who] = bucket.get(who, 0) + amount
            self._save()
            return None

    def give_back(self, kind: str, who: str | None = None) -> None:
        """Undoes one count (from the total and, if named, from that user)."""
        self.give_back_units(kind, who, 1)

    def give_back_units(self, kind: str, who: str | None, amount: int) -> None:
        if amount < 0:
            raise ValueError("usage amount must be nonnegative")
        with self._lock:
            self._roll()
            bucket = self._counts.get(kind, {})
            for key in ("*", who):
                if key is not None and bucket.get(key, 0) > 0:
                    bucket[key] = max(0, bucket[key] - amount)
            self._save()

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
        self._model_slots = threading.BoundedSemaphore(limits.llm_concurrent) if limits.llm_concurrent else None
        self._store_locks: dict[str, threading.Lock] = {}
        self._store_locks_guard = threading.Lock()
        self._hourly_by: dict[int, AttemptLimiter | None] = {}
        self._waiting = 0
        self._wait_lock = threading.Lock()
        self._sleepers = threading.BoundedSemaphore(limits.queue_max_waiting) if limits.queue_max_waiting else None
        self.tier_of: Callable[[str], str] = lambda who: "student"  # set by the application: who -> "academic" | "student"

    # --- tiers: soft limits, hard limits, slowing ------------------------------------------------------

    def tier(self, who: str, exempt: bool = False) -> str:
        if exempt:
            return "exempt"
        return "student" if who.startswith("ip:") else self.tier_of(who)

    def percent(self, who: str, exempt: bool) -> int:
        tier = self.tier(who, exempt)
        return 0 if tier == "exempt" else self.limits.academic_percent if tier == "academic" else self.limits.student_percent

    def soft(self, base: int, who: str, exempt: bool) -> int:
        """The per-user number a tier may use freely; 0 = no limit."""
        return 0 if not base or exempt else max(1, base * self.percent(who, exempt) // 100)

    def hard(self, base: int, who: str, exempt: bool) -> int:
        """Where requests are refused; 0 = no limit."""
        soft = self.soft(base, who, exempt)
        return soft * max(100, self.limits.hard_percent) // 100 if soft else 0

    def _hourly_for(self, who: str, exempt: bool) -> AttemptLimiter | None:
        hard = self.hard(self.limits.llm_per_hour, who, exempt)
        if not hard:
            return None
        if hard not in self._hourly_by:
            self._hourly_by[hard] = AttemptLimiter(hard, 60 * 60)
        return self._hourly_by[hard]

    def slowdown(self, who: str, exempt: bool) -> float:
        """Seconds a model request waits before it is sent because its person is past the soft limit of the day (0 = none)."""
        lim = self.limits
        if not lim.slowdown_seconds or exempt:
            return 0.0
        kind = self._budget("llm", who, 0)[0]
        token_kind = self._budget("llm_tokens", who, 0)[0]
        past_requests = (s := self.soft(lim.llm_per_day, who, exempt)) and self.ledger.used(kind, who) >= s
        past_tokens = (s := self.soft(lim.llm_token_estimate_per_day, who, exempt)) and self.ledger.used(token_kind, who) >= s
        return float(lim.slowdown_seconds) if past_requests or past_tokens else 0.0

    def pause(self, who: str, exempt: bool) -> None:
        """Slows a request of a person past the soft limit. Nothing is waited for by a request that would be refused anyway
        (checked without counting), and only a bounded number are slowed at once: past that the request is turned away
        as busy rather than holding yet another worker."""
        wait = self.slowdown(who, exempt)
        if not wait or self.llm(who, exempt, count=False) is not None:
            return
        if self._sleepers is not None and not self._sleepers.acquire(blocking=False):
            raise LimitReached("The model is busy; try again shortly.")
        try:
            time.sleep(wait)
        finally:
            if self._sleepers is not None:
                self._sleepers.release()

    def overview(self) -> dict:
        """Today's totals of the whole installation against its limits and the settings that decide flexibility, for the
        operator. Counts only; nothing of anybody's content."""
        lim, used = self.limits, self.ledger.used

        def line(key: str, kind: str, total: int) -> dict:
            n, anon = used(kind), used(f"{kind}_anonymous")
            return {"key": key, "used": n, "anonymous": anon, "limit": total,
                    "percent": round(100 * n / total) if total else None}

        return {"rows": [line("admin.llm_today", "llm", lim.llm_per_day_total),
                         line("account.usage_tokens", "llm_tokens", lim.llm_token_estimate_per_day_total),
                         line("account.usage_speech", "speech", lim.speech_per_day_total)],
                "settings": {"student_percent": lim.student_percent, "academic_percent": lim.academic_percent,
                             "hard_percent": lim.hard_percent, "slowdown_seconds": lim.slowdown_seconds,
                             "queue_wait_seconds": lim.queue_wait_seconds, "queue_max_waiting": lim.queue_max_waiting,
                             "llm_concurrent": lim.llm_concurrent, "llm_per_day": lim.llm_per_day}}

    def snapshot(self, who: str, exempt: bool) -> dict:
        """What one person has used today against what their tier may use, for the screen that shows it."""
        lim = self.limits
        tier = self.tier(who, exempt)
        rows = []
        for key, kind, base in (("account.usage_models", "llm", lim.llm_per_day), ("account.usage_tokens", "llm_tokens", lim.llm_token_estimate_per_day),
                                ("account.usage_speech", "speech", lim.speech_per_day)):
            used = self.ledger.used(self._budget(kind, who, 0)[0], who)
            soft, hard = self.soft(base, who, exempt), self.hard(base, who, exempt)
            rows.append({"key": key, "used": used, "soft": soft, "hard": hard,
                         "state": "unlimited" if not soft else "refused" if used >= hard else "slowed" if used >= soft and lim.slowdown_seconds
                         else "over" if used >= soft else "warn" if used * 5 >= soft * 4 else "ok"})
        return {"tier": tier, "rows": rows, "slowdown_seconds": lim.slowdown_seconds,
                "resets": (datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
                           + timedelta(days=1)).strftime("%H:%M UTC")}

    @staticmethod
    def _budget(kind: str, who: str, total: int) -> tuple[str, int]:
        """Which installation-wide budget this caller draws on."""
        if who.startswith("ip:"):  # not signed in: a separate, smaller one
            return f"{kind}_anonymous", max(1, total // 10) if total else 0
        return kind, total

    # --- model requests and other counted actions ---------------------------

    @contextmanager
    def model_slot(self) -> Iterator[None]:
        """Reject excess concurrent model work before spending a request quota."""
        if self._model_slots is None:
            yield
            return
        if not self._model_slots.acquire(blocking=False):
            # under heavy demand a request waits its turn instead of being turned away, but only a bounded number do
            # (a waiting request holds one of the server's workers), and never longer than the configured time
            wait, cap = self.limits.queue_wait_seconds, self.limits.queue_max_waiting
            with self._wait_lock:
                may_wait = bool(wait) and (not cap or self._waiting < cap)
                if may_wait:
                    self._waiting += 1
            if not may_wait:
                raise LimitReached("The model is busy; try again shortly.")
            try:
                got = self._model_slots.acquire(timeout=wait)
            finally:
                with self._wait_lock:
                    self._waiting -= 1
            if not got:
                raise LimitReached("The model is busy; try again shortly.")
        try:
            yield
        finally:
            self._model_slots.release()

    def llm(self, who: str, exempt: bool, *, characters: int = 0, count: bool = True,
            estimated_tokens: int | None = None, project_id: str | None = None) -> Refusal | None:
        lim = self.limits
        if lim.llm_input_chars and characters > lim.llm_input_chars:
            return Refusal("limit.input_too_long", lim.llm_input_chars)
        estimate = max(1, characters + 1024) if estimated_tokens is None else max(1, estimated_tokens)
        with self._hour_lock:
            hourly = self._hourly_for(who, exempt)
            if hourly is not None and hourly.blocked(who):
                return Refusal("limit.llm_hour", hourly.max_attempts)
            per_user = self.hard(lim.llm_per_day, who, exempt)
            kind, total = self._budget("llm", who, lim.llm_per_day_total)
            if count:
                token_kind, token_total = self._budget("llm_tokens", who, lim.llm_token_estimate_per_day_total)
                token_user_limit = self.hard(lim.llm_token_estimate_per_day, who, exempt)
                token_refusal = self.ledger.take_units(token_kind, who, estimate, per_user=token_user_limit,
                                                       total=token_total)
                if token_refusal:
                    return Refusal("limit.model_tokens", token_user_limit if token_refusal == "user" else token_total)
                project_kind = f"project:{project_id}:llm_tokens" if project_id else None
                if project_kind and self.ledger.take_units(project_kind, None, estimate,
                                                           total=lim.llm_token_estimate_per_project_day):
                    self.ledger.give_back_units(token_kind, who, estimate)
                    return Refusal("limit.project_tokens", lim.llm_token_estimate_per_project_day)
                reached = self.ledger.take(kind, who, per_user=per_user, total=total)
                if reached is None and hourly is not None:
                    hourly.record(who)
                if reached:
                    self.ledger.give_back_units(token_kind, who, estimate)
                    if project_kind:
                        self.ledger.give_back_units(project_kind, None, estimate)
            elif total and self.ledger.used(kind) >= total:
                reached = "total"
            else:
                reached = "user" if per_user and self.ledger.used(kind, who) >= per_user else None
        if reached == "user":
            return Refusal("limit.llm_day", per_user)
        return Refusal("limit.total", total) if reached else None

    def counted(self, kind: str, who: str, exempt: bool) -> Refusal | None:
        """`kind` is "speech" or "checks"."""
        per_user, total = {
            "speech": (self.limits.speech_per_day, self.limits.speech_per_day_total),
            "checks": (self.limits.checks_per_day, 0),
        }[kind]
        budget, total = self._budget(kind, who, total)
        per_user = self.hard(per_user, who, exempt)
        reached = self.ledger.take(budget, who, per_user=per_user, total=total)
        if reached == "user":
            return Refusal(f"limit.{kind}", per_user)
        return Refusal("limit.total", total) if reached else None

    def uncount(self, kind: str, who: str) -> None:
        """For a request that `counted` and that was then rejected unprocessed."""
        self.ledger.give_back(self._budget(kind, who, 0)[0], who)

    def used_by(self, kind: str, who: str) -> int:
        return self.ledger.used(self._budget(kind, who, 0)[0], who)

    @contextmanager
    def new_account(self) -> Iterator[bool]:
        """Yields whether one more account may be created today. If creating
        it then fails, it does not count: failed attempts must not use up
        everybody's budget."""
        allowed = self.ledger.take("accounts", None, total=self.limits.new_accounts_per_day) is None
        try:
            yield allowed
        except BaseException:
            if allowed:
                self.ledger.give_back("accounts")
            raise

    def signup_mail(self, address_of_sender: str) -> bool:
        """Whether one more sign-up request by e-mail is allowed (and counts it)."""
        lim = self.limits
        reached = self.ledger.take("signup_mail", f"ip:{address_of_sender}", per_user=lim.signup_mails_per_ip_per_day,
                                   total=lim.signup_mails_per_day)
        if reached == "total":
            log.error("the daily budget for sign-up mails (%d) is used up", lim.signup_mails_per_day)
        return reached is None

    # --- stored data ---------------------------------------------------------

    def writing(self, repo: DHRARepo) -> threading.Lock:
        """Hold this from asking for room until the data is written, or
        simultaneous uploads would all see the same free space."""
        with self._store_locks_guard:
            return self._store_locks.setdefault(str(repo.root), threading.Lock())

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

    def __init__(self, config: LLMConfig, ask: Callable[[int, int], str | None],
                 slot: Callable[[], ContextManager[None]] | None = None, before: Callable[[], None] | None = None):
        super().__init__(config)
        self._ask = ask
        self._slot = slot
        self._before = before

    def complete(self, messages: list[dict], **kwargs) -> str:
        if self._before is not None:
            self._before()  # a person past the soft limit is slowed here, before taking a model slot that others could use
        with self._slot() if self._slot is not None else nullcontext():
            inputs = [str(m.get("content", "")) for m in messages]
            characters = sum(len(item) for item in inputs)
            # UTF-8 bytes plus the requested output ceiling is a conservative
            # reservation, not a provider-reported billable token count.
            estimate = sum(len(item.encode("utf-8")) for item in inputs) + max(0, int(kwargs.get("max_tokens", 1024)))
            refusal = self._ask(characters, estimate)
            if refusal is not None:
                raise LimitReached(refusal)
            return super().complete(messages, **kwargs)
