"""Adapters for providers that need no key. Response shapes were checked
against live responses on 2026-12-03; licence and limits are those listed in
docs/phase0/academic/PROVIDER_ELIGIBILITY_MATRIX.md and must be re-read by a
person before a provider is enabled for an institution."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable
from urllib.parse import quote

from dhra.discovery.model import Record, clean_doi, clean_text, web_link
from dhra.source_registry import RateLimitSpec, SourceEntry

IDENTIFY = "DHRA/0.0.1 (Digital Humanities Research Assistant)"


@dataclass(frozen=True)
class Provider:
    entry: SourceEntry
    documentation: str
    licence_note: str
    daily_limit: int  # of this installation, well under the provider's own allowance
    request: Callable[[str, str, int], tuple[str, dict]]  # (query, doi, rows) -> (url, parameters)
    parse: Callable[[dict], list[Record]]

    @property
    def id(self) -> str:
        return self.entry.id

    @property
    def name(self) -> str:
        return self.entry.name


def _entry(pid: str, name: str, requests: int, seconds: float, licence: str) -> SourceEntry:
    return SourceEntry(id=pid, name=name, access="api", rate_limit=RateLimitSpec(requests, seconds), identify_as=IDENTIFY,
                       bulk_download="prohibited", redistribution="permitted", tdm_basis=licence, robots_respected=True)


def _first(value: object) -> str:
    return clean_text(value[0]) if isinstance(value, list) and value else ""


def _dicts(value: object) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _year(value: object) -> int | None:
    text = str(value)[:4]
    return int(text) if text.isdigit() and 0 < int(text) <= 2100 else None


def _records(items: list[dict], one: Callable[[dict], dict]) -> list[Record]:
    found = []
    for item in items:
        try:
            found.append(Record.from_dict(one(item)))
        except (ValueError, TypeError, AttributeError, KeyError, IndexError):
            continue  # one odd record must not lose the others
    return found


# --- Crossref ---------------------------------------------------------------

_CROSSREF_TYPES = {"journal-article": "journal-article", "book": "book", "monograph": "book", "edited-book": "book",
                   "reference-book": "book", "book-chapter": "book-chapter", "dissertation": "dissertation",
                   "proceedings-article": "conference-paper", "dataset": "dataset", "posted-content": "preprint", "report": "report"}


def _crossref_request(query: str, doi: str, rows: int) -> tuple[str, dict]:
    if doi:
        return f"https://api.crossref.org/works/{quote(doi, safe='/')}", {}
    return "https://api.crossref.org/works", {"query.bibliographic": query, "rows": rows}


def _crossref_record(item: dict) -> dict:
    people = _dicts(item.get("author")) or _dicts(item.get("editor"))
    dates = ((item.get("issued") or {}).get("date-parts") or [[None]])[0]
    licences = _dicts(item.get("license"))
    return {
        "title": _first(item.get("title")),
        "authors": [" ".join(filter(None, [p.get("given"), p.get("family")])) or p.get("name", "") for p in people],
        "year": _year(dates[0] if dates else None), "type": _CROSSREF_TYPES.get(item.get("type"), "other"),
        "doi": item.get("DOI"), "isbn": item.get("ISBN") or [], "container": _first(item.get("container-title")),
        "publisher": item.get("publisher"), "language": item.get("language"),
        "url": web_link(item.get("URL")), "licence": licences[0].get("URL", "") if licences else "",
        "cited_by": item.get("is-referenced-by-count"), "providers": [("crossref", item.get("DOI") or "")],
    }


def _crossref_parse(data: dict) -> list[Record]:
    message = data.get("message") or {}
    return _records(_dicts(message.get("items")) if "items" in message else [message], _crossref_record)


# --- OpenAlex ---------------------------------------------------------------

_OPENALEX_TYPES = {"article": "journal-article", "review": "journal-article", "book": "book", "book-chapter": "book-chapter",
                   "dissertation": "dissertation", "dataset": "dataset", "preprint": "preprint", "report": "report"}


def _openalex_request(query: str, doi: str, rows: int) -> tuple[str, dict]:
    if doi:
        return "https://api.openalex.org/works", {"filter": f"doi:{doi}"}
    return "https://api.openalex.org/works", {"search": query, "per_page": rows}


def _openalex_record(item: dict) -> dict:
    location = item.get("primary_location") or {}
    access = item.get("open_access") or {}
    return {
        "title": item.get("title") or item.get("display_name"),
        "authors": [(a.get("author") or {}).get("display_name", "") for a in _dicts(item.get("authorships"))],
        "year": item.get("publication_year"), "type": _OPENALEX_TYPES.get(item.get("type"), "other"),
        "doi": item.get("doi"), "container": (location.get("source") or {}).get("display_name"),
        "language": item.get("language"), "url": web_link(location.get("landing_page_url")) or web_link(item.get("doi")),
        "licence": location.get("license"), "open_access": access.get("is_oa"), "cited_by": item.get("cited_by_count"),
        "providers": [("openalex", str(item.get("id", "")).rsplit("/", 1)[-1])],
    }


def _openalex_parse(data: dict) -> list[Record]:
    return _records(_dicts(data.get("results")), _openalex_record)


# --- DataCite ---------------------------------------------------------------

_DATACITE_TYPES = {"Dataset": "dataset", "Book": "book", "BookChapter": "book-chapter", "Dissertation": "dissertation",
                   "JournalArticle": "journal-article", "ConferencePaper": "conference-paper", "Preprint": "preprint",
                   "Report": "report"}


def _datacite_request(query: str, doi: str, rows: int) -> tuple[str, dict]:
    if doi:
        return f"https://api.datacite.org/dois/{quote(doi, safe='/')}", {}
    return "https://api.datacite.org/dois", {"query": query, "page[size]": rows}


def _datacite_record(item: dict) -> dict:
    a = item.get("attributes") or {}
    rights = _dicts(a.get("rightsList"))
    publisher = a.get("publisher")
    return {
        "title": (_dicts(a.get("titles")) or [{}])[0].get("title"),
        "authors": [c.get("name", "") for c in _dicts(a.get("creators")) if c.get("name") != "Unknown"],
        "year": _year(a.get("publicationYear")),
        "type": _DATACITE_TYPES.get((a.get("types") or {}).get("resourceTypeGeneral"), "other"),
        "doi": a.get("doi"), "container": (a.get("container") or {}).get("title"),
        "publisher": publisher.get("name") if isinstance(publisher, dict) else publisher,
        "language": a.get("language"), "url": web_link(a.get("url")),
        "licence": rights[0].get("rightsUri", "") if rights else "",
        "cited_by": a.get("citationCount"), "providers": [("datacite", a.get("doi") or "")],
    }


def _datacite_parse(data: dict) -> list[Record]:
    items = data.get("data")
    return _records(_dicts(items) if isinstance(items, list) else _dicts([items]), _datacite_record)


PROVIDERS: dict[str, Provider] = {p.id: p for p in (
    Provider(_entry("crossref", "Crossref", 3, 1.0, "open_licence"),
             "https://www.crossref.org/documentation/retrieve-metadata/rest-api/access-and-authentication/",
             "Bibliographic metadata; public pool without a mail address.", 2000, _crossref_request, _crossref_parse),
    Provider(_entry("openalex", "OpenAlex", 5, 1.0, "open_licence"),
             "https://help.openalex.org/api-reference/authentication",
             "CC0 metadata. Keyless use has a small daily allowance shared by the whole installation.", 80,
             _openalex_request, _openalex_parse),
    Provider(_entry("datacite", "DataCite", 1, 1.0, "open_licence"), "https://support.datacite.org/docs/rate-limit",
             "Metadata of research data and repository publications.", 1000, _datacite_request, _datacite_parse),
)}


def enabled_providers(environ: dict[str, str] | None = None) -> list[Provider]:
    env = os.environ if environ is None else environ
    named = [n.strip().lower() for n in env.get("DHRA_DISCOVERY_PROVIDERS", "").split(",") if n.strip()]
    unknown = [n for n in named if n not in PROVIDERS]
    if unknown:
        raise ValueError(f"DHRA_DISCOVERY_PROVIDERS names unknown providers: {', '.join(unknown)}")
    return [PROVIDERS[n] for n in dict.fromkeys(named)]
