"""Federated search: bounded, logged, and honest about what was not asked."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone

import requests

from dhra.discovery.model import Record, clean_doi, deduplicate
from dhra.discovery.providers import Provider
from dhra.rate_limit import RateLimiter, RateLimitExceeded
from dhra.repo import DHRARepo

MAX_QUERY_CHARS = 500
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
TIMEOUT = 20.0
_MAX_WAIT = 5.0


@dataclass(frozen=True)
class Outcome:
    provider: str
    ok: bool
    count: int = 0
    problem: str = ""  # "limit" | "quota" | "failed"


@dataclass(frozen=True)
class SearchResult:
    records: tuple[Record, ...]
    outcomes: tuple[Outcome, ...]

    @property
    def partial(self) -> bool:
        return any(not o.ok for o in self.outcomes)


class Allowance:
    """Requests per provider and day, for the whole process. Conservative and
    in memory; since no key is ever sent, exceeding a provider's own limit
    costs nothing but a refusal."""

    def __init__(self) -> None:
        self._used: dict[tuple[str, str], int] = {}
        self._stopped: set[tuple[str, str]] = set()
        self._lock = threading.Lock()

    @staticmethod
    def _key(provider: Provider) -> tuple[str, str]:
        return provider.id, datetime.now(timezone.utc).date().isoformat()

    def take(self, provider: Provider) -> bool:
        key = self._key(provider)
        with self._lock:
            if key in self._stopped or self._used.get(key, 0) >= provider.daily_limit:
                return False
            self._used[key] = self._used.get(key, 0) + 1
            return True

    def stop(self, provider: Provider) -> None:
        with self._lock:
            self._stopped.add(self._key(provider))


_allowance = Allowance()
_limiter = RateLimiter()


def _ask(provider: Provider, query: str, doi: str, rows: int, session: requests.Session, limiter: RateLimiter) -> list[Record] | str:
    url, params = provider.request(query, doi, rows)
    deadline = time.monotonic() + _MAX_WAIT
    while True:
        try:
            limiter.check(provider.entry)
            break
        except RateLimitExceeded:
            if time.monotonic() > deadline:
                return "limit"
            time.sleep(max(limiter.wait_time(provider.entry), 0.05))
    try:
        response = session.get(url, params=params, headers={"User-Agent": provider.entry.identify_as}, timeout=TIMEOUT,
                               allow_redirects=False)
        if response.status_code == 429:
            return "quota"
        if response.status_code == 404 and doi:
            return []
        if response.status_code != 200 or len(response.content) > MAX_RESPONSE_BYTES:
            return "failed"
        data = response.json()
    except (requests.RequestException, ValueError):
        return "failed"
    return provider.parse(data) if isinstance(data, dict) else "failed"


def search(
    repo: DHRARepo,
    query: str,
    *,
    providers: list[Provider],
    rows: int = 15,
    year_from: int | None = None,
    year_to: int | None = None,
    record_type: str = "",
    session: requests.Session | None = None,
    allowance: Allowance | None = None,
    limiter: RateLimiter | None = None,
    task: str | None = None,
) -> SearchResult:
    query = " ".join(query.split())
    if not query or len(query) > MAX_QUERY_CHARS:
        raise ValueError(f"A search needs a query of at most {MAX_QUERY_CHARS} characters.")
    doi = clean_doi(query)
    session = session or requests.Session()
    allowance = allowance or _allowance
    limiter = limiter or _limiter
    rows = max(1, min(rows, 25))
    found: list[Record] = []
    outcomes: list[Outcome] = []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    for provider in providers:  # one after another: the VM is small and each answer is bounded
        if not allowance.take(provider):
            outcomes.append(Outcome(provider.id, False, problem="quota"))
            continue
        repo.log_tool_invocation(tool="literature_search", purpose="literature_search",
                                 parameters={"query": query, "provider": provider.id}, task=task)
        answer = _ask(provider, query, doi, rows, session, limiter)
        if isinstance(answer, str):
            if answer == "quota":
                allowance.stop(provider)
            repo.record_access_failure(source_id=provider.id, reason=f"literature search: {answer}", task=task)
            outcomes.append(Outcome(provider.id, False, problem=answer))
            continue
        outcomes.append(Outcome(provider.id, True, count=len(answer)))
        found.extend(replace(r, retrieved_at=now) for r in answer)

    def wanted(record: Record) -> bool:  # what a provider does not say is kept, not guessed away
        if record.year is not None and ((year_from and record.year < year_from) or (year_to and record.year > year_to)):
            return False
        return not record_type or record.type in (record_type, "other")

    return SearchResult(tuple(r for r in deduplicate(found) if wanted(r)), tuple(outcomes))
