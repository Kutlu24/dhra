"""From a catalogue record to a source in the corpus (Master 39): a document
the researcher is entitled to upload, or the open-access copy that OpenAlex
itself names. Never through a paywall or a sign-in: no cookies, no
credentials, public addresses only, robots.txt respected, and nothing but a
PDF is taken. Downloading is an ASK action: the address and licence are shown
first.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import requests

from dhra.discovery.model import Record, web_link
from dhra.discovery.providers import PROVIDERS
from dhra.discovery.saved import saved
from dhra.discovery.search import Allowance, _allowance, _limiter
from dhra.event_watch import EventWatchError, _PinnedTLS, _public_ip
from dhra.permissions import ActionSpec, PermissionClass, check_permission
from dhra.rate_limit import RateLimiter, RateLimitExceeded
from dhra.repo import DHRARepo
from dhra.source_registry import RateLimitSpec, SourceEntry

AGENT = "DHRA/0.1 (research prototype; https://github.com/Kutlu24/dhra)"
MAX_REDIRECTS = 4
MAX_COPIES = 5
TOOL = "acquire_open_access"
DOWNLOADS = SourceEntry(id="open_access_download", name="Open-access copy", access="api", rate_limit=RateLimitSpec(requests=1, per_seconds=3),
                        identify_as=AGENT, bulk_download="prohibited", file_download="permitted", redistribution="prohibited",
                        tdm_basis="open_licence", robots_respected=True)


class FullTextError(Exception):
    """The message is a translation key suffix."""


@dataclass(frozen=True)
class OpenCopy:
    url: str
    licence: str  # as OpenAlex states it; "" = no licence stated


def record_on_list(repo: DHRARepo, record_id: str) -> Record:
    record = next((r for r in saved(repo) if r.record_id == record_id), None)
    if record is None:
        raise FullTextError("unknown")
    return record


def link(repo: DHRARepo, record_id: str, item_id: str, how: str, *, actor: str) -> None:
    repo.events.append("bibliography.linked", record_id=record_id, item_id=item_id, how=how, actor=actor)


def linked(repo: DHRARepo) -> dict[str, list[str]]:
    present = repo.projection().items
    found: dict[str, list[str]] = {}
    for e in repo.events.read_all():
        if e["type"] == "bibliography.linked" and e["item_id"] in present:
            found.setdefault(e["record_id"], []).append(e["item_id"])
    return found


def find_open_copy(repo: DHRARepo, record: Record, **kw) -> OpenCopy:
    return find_open_copies(repo, record, **kw)[0]


def find_open_copies(repo: DHRARepo, record: Record, *, session: requests.Session | None = None,
                     allowance: Allowance | None = None, limiter: RateLimiter | None = None) -> list[OpenCopy]:
    """Asks OpenAlex again: an address that came back from the browser is not trusted."""
    provider = PROVIDERS["openalex"]
    if not record.doi:
        raise FullTextError("no_doi")
    if not (allowance or _allowance).take(provider):
        raise FullTextError("quota")
    repo.log_tool_invocation(tool="literature_search", purpose="open_access_lookup",
                             parameters={"query": f"doi:{record.doi}", "provider": provider.id})
    try:
        (limiter or _limiter).check(provider.entry)
        reply = (session or requests.Session()).get(
            "https://api.openalex.org/works", params={"filter": f"doi:{record.doi}"},
            headers={"User-Agent": AGENT}, timeout=30, allow_redirects=False)
        if reply.status_code != 200:
            raise FullTextError("failed")
        results = reply.json().get("results") or []
        work = results[0] if results else {}
        # OpenAlex's preferred copy often has no direct PDF; its other open locations are just as much its word
        places = [work.get("best_oa_location") or {}, *(work.get("locations") or [])]
    except RateLimitExceeded as exc:
        raise FullTextError("quota") from exc
    except (requests.exceptions.RequestException, ValueError, AttributeError, TypeError, IndexError) as exc:
        raise FullTextError("failed") from exc
    copies: dict[str, OpenCopy] = {}
    for place in places:
        if isinstance(place, dict) and place.get("is_oa") and (url := web_link(place.get("pdf_url"))).startswith("https://"):
            copies.setdefault(url, OpenCopy(url, str(place.get("license") or "")[:100]))
    if not copies:
        raise FullTextError("none")
    return list(copies.values())[:MAX_COPIES]


def _get(url: str, max_bytes: int) -> tuple[int, dict, bytes]:
    """One request to a public https address, pinned, without redirects, cookies or proxy settings."""
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise FullTextError("refused")
    try:
        ip = _public_ip(parsed.hostname, parsed.port or 443)
    except (EventWatchError, ValueError) as exc:
        raise FullTextError("refused") from exc
    netloc = (f"[{ip}]" if ":" in ip else ip) + (f":{parsed.port}" if parsed.port else "")
    session = requests.Session()
    session.trust_env = False
    session.mount("https://", _PinnedTLS(parsed.hostname))
    try:
        with session.get(parsed._replace(netloc=netloc).geturl(), headers={"Host": parsed.netloc, "User-Agent": AGENT},
                         timeout=60, allow_redirects=False, stream=True) as reply:
            chunks, size = [], 0
            for chunk in reply.iter_content(65536):
                size += len(chunk)
                if size > max_bytes:
                    raise FullTextError("too_large")
                chunks.append(chunk)
            return reply.status_code, {k.lower(): v for k, v in reply.headers.items()}, b"".join(chunks)
    except requests.exceptions.RequestException as exc:
        raise FullTextError("failed") from exc


def _robots_allow(url: str, get: Callable) -> bool:
    parsed = urlsplit(url)
    address = f"https://{parsed.netloc}/robots.txt"
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, body = get(address, 500_000)
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            address = urljoin(address, headers["location"])
            continue
        if status == 200:
            rules = RobotFileParser()
            rules.parse(body.decode("utf-8", errors="replace").splitlines())
            return rules.can_fetch("DHRA", url)
        return 400 <= status < 500 and status not in (401, 403, 429)  # no rules file: allowed; anything unclear: not
    return False


def download(url: str, max_bytes: int, *, get: Callable | None = None, limiter: RateLimiter | None = None) -> tuple[bytes, str]:
    """(pdf bytes, the address they came from)"""
    get = get or _get
    try:
        (limiter or _limiter).check(DOWNLOADS)
    except RateLimitExceeded as exc:
        raise FullTextError("quota") from exc
    for _ in range(MAX_REDIRECTS + 1):
        if not url.startswith("https://"):  # also after a redirect
            raise FullTextError("refused")
        if not _robots_allow(url, get):
            raise FullTextError("robots")
        status, headers, body = get(url, max_bytes)
        if status in (301, 302, 303, 307, 308) and headers.get("location"):
            url = urljoin(url, headers["location"])
            continue
        if status in (401, 402, 403):
            raise FullTextError("restricted")
        if status != 200 or not body.startswith(b"%PDF-"):  # a sign-in or landing page is not the publication
            raise FullTextError("not_pdf")
        return body, url
    raise FullTextError("failed")


def approval_summary(record: Record, copy: OpenCopy) -> str:
    return f"Acquire the open-access copy of {record.doi} from {copy.url} (licence: {copy.licence or 'not stated'})."


def acquire(repo: DHRARepo, record: Record, copy: OpenCopy, *, max_bytes: int, actor: str,
            get: Callable | None = None, limiter: RateLimiter | None = None) -> tuple[str, str]:
    """(item_id, rep_id). Requires an approval for exactly this address and licence."""
    summary = approval_summary(record, copy)
    check_permission(repo, PermissionClass.ASK, ActionSpec(tool=TOOL, summary=summary,
                     details={"record_id": record.record_id, "url": copy.url}), actor=actor)
    repo.log_tool_invocation(tool=TOOL, purpose="full_text_acquisition", parameters={"url": copy.url, "doi": record.doi})
    data, final = download(copy.url, max_bytes, get=get, limiter=limiter)
    item_id, rep_id = repo.ingest_pdf(data, source_id=DOWNLOADS.id, access_basis="open_licence" if copy.licence else "unknown",
                                      licence_id=copy.licence or None, redistributable=None, original_reference=final)
    link(repo, record.record_id, item_id, "open_access", actor=actor)
    return item_id, rep_id
