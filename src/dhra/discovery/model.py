"""One bibliographic representation for every provider, and conservative
deduplication. This is about catalogue records; it says nothing about
whether two historical sources are independent (dhra.independence)."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import asdict, dataclass, replace
from urllib.parse import urlsplit

TYPES = ("journal-article", "book", "book-chapter", "dissertation", "conference-paper", "dataset", "preprint", "report", "other")
_MAX_TEXT = 1000
_MAX_NAMES = 100
_DOI = re.compile(r"^10\.\d{4,9}/\S+$")


def clean_text(value: object) -> str:
    """Outside text: one line, no control characters, bounded."""
    if not isinstance(value, str):
        return ""
    value = re.sub(r"<[^>]{0,200}>", "", value)  # Crossref titles may carry markup
    return " ".join("".join(c if c.isprintable() else " " for c in value).split())[:_MAX_TEXT]


def clean_doi(value: object) -> str:
    text = clean_text(value).lower()
    text = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", text)
    return text if _DOI.match(text) else ""


def web_link(value: object) -> str:
    if not isinstance(value, str) or value != value.strip() or any(not c.isprintable() or c == " " for c in value):
        return ""
    try:
        parsed = urlsplit(value)
        valid = parsed.scheme in ("http", "https") and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return ""
    return value[:2000] if valid else ""


@dataclass(frozen=True)
class Record:
    title: str
    authors: tuple[str, ...] = ()
    year: int | None = None
    type: str = "other"
    doi: str = ""
    isbn: tuple[str, ...] = ()
    container: str = ""  # journal or book title
    publisher: str = ""
    language: str = ""
    url: str = ""
    licence: str = ""
    open_access: bool | None = None  # None: the provider does not say
    cited_by: int | None = None
    providers: tuple[tuple[str, str], ...] = ()  # (provider, its identifier)
    retrieved_at: str = ""

    @property
    def record_id(self) -> str:
        basis = self.doi or "|".join([_fold(self.title), _fold(self.authors[0]) if self.authors else "", str(self.year), self.type,
                                      self.url])
        return hashlib.sha256(basis.encode()).hexdigest()[:16]

    def to_dict(self) -> dict:
        return {**asdict(self), "record_id": self.record_id}

    @classmethod
    def from_dict(cls, raw: object) -> "Record":
        """Also for data that went through a browser: everything is cleaned."""
        if not isinstance(raw, dict) or not clean_text(raw.get("title")):
            raise ValueError("not a bibliographic record")

        def names(key: str) -> tuple[str, ...]:
            values = raw.get(key)
            return tuple(filter(None, map(clean_text, values[:_MAX_NAMES]))) if isinstance(values, (list, tuple)) else ()

        def number(key: str) -> int | None:
            value = raw.get(key)
            return value if type(value) is int and 0 <= value < 10**9 else None

        providers = raw.get("providers")
        return cls(
            title=clean_text(raw["title"]), authors=names("authors"), year=number("year"),
            type=raw.get("type") if raw.get("type") in TYPES else "other",
            doi=clean_doi(raw.get("doi")), isbn=names("isbn"), container=clean_text(raw.get("container")),
            publisher=clean_text(raw.get("publisher")), language=clean_text(raw.get("language"))[:20],
            url=web_link(raw.get("url")), licence=clean_text(raw.get("licence")),
            open_access=raw.get("open_access") if isinstance(raw.get("open_access"), bool) else None,
            cited_by=number("cited_by"),
            providers=tuple((clean_text(p[0]), clean_text(p[1])) for p in providers[:10]
                            if isinstance(p, (list, tuple)) and len(p) == 2) if isinstance(providers, (list, tuple)) else (),
            retrieved_at=clean_text(raw.get("retrieved_at"))[:40],
        )


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(re.findall(r"\w+", "".join(c for c in decomposed if not unicodedata.combining(c))))


def _surname(author: str) -> str:
    folded = _fold(author.split(",")[0] if "," in author else author).split()
    return folded[-1] if folded else ""


def _same_without_doi(a: Record, b: Record) -> bool:
    """Only when everything that tells editions and versions apart is known
    and equal. Two different DOIs are never one publication here."""
    if a.doi and b.doi:
        return False
    if not (a.authors and b.authors and a.year and b.year) or a.type == "other":
        return False
    if a.isbn and b.isbn and not set(a.isbn) & set(b.isbn):
        return False  # another edition
    if a.language and b.language and a.language[:2] != b.language[:2]:
        return False  # a translation
    return (a.type, a.year, _fold(a.title), _surname(a.authors[0])) == (b.type, b.year, _fold(b.title), _surname(b.authors[0]))


def _merge(a: Record, b: Record) -> Record:
    """`a` keeps what it says; gaps are filled from `b`."""
    filled = {name: getattr(b, name) for name in ("authors", "year", "doi", "isbn", "container", "publisher", "language",
                                                  "url", "licence", "open_access", "cited_by")
              if getattr(a, name) in ("", (), None) and getattr(b, name) not in ("", (), None)}
    if a.type == "other":
        filled["type"] = b.type
    return replace(a, providers=tuple(dict.fromkeys(a.providers + b.providers)), **filled)


def deduplicate(records: list[Record]) -> list[Record]:
    merged: list[Record] = []
    by_doi: dict[str, int] = {}
    for record in records:
        at = by_doi.get(record.doi) if record.doi else None
        if at is None:
            at = next((i for i, other in enumerate(merged) if _same_without_doi(other, record)), None)
        if at is None:
            at = len(merged)
            merged.append(record)
        else:
            merged[at] = _merge(merged[at], record)
        if merged[at].doi:
            by_doi[merged[at].doi] = at
    return merged
