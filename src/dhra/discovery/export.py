"""BibTeX, RIS, CSL-JSON and CSV. Nothing is filled in that a record lacks."""

from __future__ import annotations

import csv
import io
import json

from dhra.discovery.model import Record

_BIBTEX = {"journal-article": "article", "book": "book", "book-chapter": "incollection", "dissertation": "phdthesis",
           "conference-paper": "inproceedings", "report": "techreport"}
_RIS = {"journal-article": "JOUR", "book": "BOOK", "book-chapter": "CHAP", "dissertation": "THES", "conference-paper": "CPAPER",
        "dataset": "DATA", "report": "RPRT"}
_CSL = {"journal-article": "article-journal", "book": "book", "book-chapter": "chapter", "dissertation": "thesis",
        "conference-paper": "paper-conference", "dataset": "dataset", "report": "report"}
_TEX = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "%": r"\%", "&": r"\&", "#": r"\#", "$": r"\$", "_": r"\_",
        "^": r"\textasciicircum{}", "~": r"\textasciitilde{}"}


def _tex(value: str) -> str:
    return "".join(_TEX.get(c, c) for c in value)


def to_bibtex(records: list[Record]) -> str:
    entries = []
    for r in records:
        container = "journal" if r.type == "journal-article" else "booktitle"
        fields = [("title", _tex(r.title)), ("author", " and ".join("{" + _tex(a) + "}" for a in r.authors)),
                  ("year", str(r.year or "")), (container, _tex(r.container)), ("publisher", _tex(r.publisher)),
                  ("doi", r.doi.replace("{", "").replace("}", "").replace("\\", "")),
                  ("isbn", _tex(", ".join(r.isbn))), ("url", r.url.replace("{", "%7B").replace("}", "%7D").replace("\\", "%5C"))]
        body = ",\n".join(f"  {k} = {{{v}}}" for k, v in fields if v)
        entries.append(f"@{_BIBTEX.get(r.type, 'misc')}{{dhra{r.record_id},\n{body}\n}}")
    return "\n\n".join(entries) + ("\n" if entries else "")


def to_ris(records: list[Record]) -> str:
    lines = []
    for r in records:
        fields = [("TY", _RIS.get(r.type, "GEN")), ("TI", r.title), *[("AU", a) for a in r.authors], ("PY", str(r.year or "")),
                  ("T2", r.container), ("PB", r.publisher), ("DO", r.doi), *[("SN", i) for i in r.isbn], ("LA", r.language),
                  ("UR", r.url)]
        lines += [f"{k}  - {v}" for k, v in fields if v] + ["ER  - ", ""]
    return "\r\n".join(lines)


def to_csl(records: list[Record]) -> str:
    items = []
    for r in records:
        item = {"id": r.record_id, "type": _CSL.get(r.type, "document"), "title": r.title,
                "author": [{"literal": a} for a in r.authors], "issued": {"date-parts": [[r.year]]} if r.year else None,
                "container-title": r.container, "publisher": r.publisher, "DOI": r.doi, "ISBN": " ".join(r.isbn),
                "language": r.language, "URL": r.url}
        items.append({k: v for k, v in item.items() if v})
    return json.dumps(items, ensure_ascii=False, indent=2)


def to_csv(records: list[Record]) -> str:
    def cell(value: object) -> str:
        text = "" if value is None else str(value)
        return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text  # never a spreadsheet formula

    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["title", "authors", "year", "type", "doi", "isbn", "container", "publisher", "language", "url", "providers",
                     "retrieved_at"])
    for r in records:
        writer.writerow(map(cell, [r.title, "; ".join(r.authors), r.year, r.type, r.doi, " ".join(r.isbn), r.container,
                                   r.publisher, r.language, r.url, " ".join(p for p, _ in r.providers), r.retrieved_at]))
    return out.getvalue()


def to_records(records: list[Record]) -> str:
    """Everything DHRA holds, with provider identifiers and retrieval times."""
    return json.dumps([r.to_dict() for r in records], ensure_ascii=False, indent=2)


FORMATS = {"records.json": (to_records, "application/json"), "bib": (to_bibtex, "application/x-bibtex"), "ris": (to_ris, "application/x-research-info-systems"),
           "json": (to_csl, "application/vnd.citationstyles.csl+json"), "csv": (to_csv, "text/csv")}
