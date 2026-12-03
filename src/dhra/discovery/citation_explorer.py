"""Backward and forward citations of one publication, from OpenAlex's recorded
citation links. A citation says that one work cites another; it says nothing
about agreement, and a count is not a measure of reliability."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone

import requests

from dhra.discovery.model import Record, clean_doi
from dhra.discovery.providers import PROVIDERS, Provider
from dhra.discovery.review import review
from dhra.discovery.search import Allowance, _allowance, _limiter, _ask
from dhra.rate_limit import RateLimiter
from dhra.repo import DHRARepo

DIRECTIONS = {"references": "cited_by", "citations": "cites"}  # OpenAlex filter names, seen from the other work


class CitationError(Exception):
    pass


@dataclass(frozen=True)
class Neighbours:
    work: Record
    direction: str
    records: tuple[Record, ...]  # newest first
    truncated: bool


def explore(repo: DHRARepo, doi: str, direction: str, *, session: requests.Session | None = None,
            allowance: Allowance | None = None, limiter: RateLimiter | None = None, rows: int = 50,
            task: str | None = None) -> Neighbours:
    base = PROVIDERS["openalex"]
    doi = clean_doi(doi)
    if not doi or direction not in DIRECTIONS:
        raise CitationError("input")
    session = session or requests.Session()
    allowance, limiter = allowance or _allowance, limiter or _limiter

    def ask(provider: Provider, doi_value: str) -> list[Record]:
        if not allowance.take(provider):
            raise CitationError("quota")
        repo.log_tool_invocation(tool="literature_search", purpose="citation_exploration",
                                 parameters={"query": f"{direction} of {doi}", "provider": provider.id}, task=task)
        answer = _ask(provider, "", doi_value, rows, session, limiter)
        if isinstance(answer, str):
            if answer == "quota":
                allowance.stop(provider)
            raise CitationError(answer)
        return answer

    found = ask(base, doi)
    if not found:
        raise CitationError("unknown")
    work = found[0]
    openalex_id = next((i for p, i in work.providers if p == "openalex"), "")
    if not (openalex_id.startswith("W") and openalex_id[1:].isdigit()):
        raise CitationError("failed")
    listing = replace(base, request=lambda query, doi_value, n: (
        "https://api.openalex.org/works",
        {"filter": f"{DIRECTIONS[direction]}:{openalex_id}", "per_page": n, "sort": "publication_date:desc"}))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    neighbours = [replace(r, retrieved_at=now) for r in ask(listing, "")]
    neighbours.sort(key=lambda r: -(r.year or 0))
    return Neighbours(work, direction, tuple(neighbours), truncated=len(neighbours) >= rows)


MAX_WATCHED = 10


def check_new_citations(repo: DHRARepo, **kw) -> tuple[int, str]:
    """On demand (or from the operator's own cron), never in the background:
    works newly citing the included publications go to the Updates page.
    Returns (number of new ones, problem that stopped the run or "")."""
    seen = {e["work_id"] for e in repo.events.read_all() if e["type"] == "literature_candidate.found"}
    included = [e.record for e in review(repo)[1] if e.decision == "include" and e.record.doi]
    found = 0
    for record in included[:MAX_WATCHED]:
        try:
            result = explore(repo, record.doi, "citations", **kw)
        except CitationError as exc:
            if str(exc) == "unknown":
                continue
            return found, str(exc)
        for r in result.records:
            work_id = next((i for p, i in r.providers if p == "openalex"), "")
            if not work_id or work_id in seen:
                continue
            seen.add(work_id)
            repo.events.append("literature_candidate.found", work_id=work_id, watch_id=f"cites:{record.record_id}",
                               title=r.title, authors=list(r.authors), publication_date=str(r.year) if r.year else None,
                               doi=r.doi or None, link=r.url or None)
            found += 1
    return found, ""
