"""The methods statement (section 11.4) as a document to attach to a paper:
Word, or a plain HTML page to print or save as PDF. Same data as the JSON."""

from __future__ import annotations

import io
from html import escape

from dhra.methods_export import MethodsStatement


def sections(m: MethodsStatement) -> list[tuple[str, list[str] | list[list[str]]]]:
    """(heading, rows): a row is a paragraph (str) or table cells (list); the
    first row of a table is its header."""
    out: list[tuple[str, list]] = [
        ("Corpus", [
            f"Corpus version {m.corpus_version}",
            f"Items included: {m.corpus_item_count}. Acquired: {m.selection_criteria['total_acquired']}, "
            f"excluded: {m.selection_criteria['total_excluded']}.",
            f"Generated {m.generated_at}",
        ]),
        ("Sources", [["Source", "Items", "Access basis", "Licences", "First retrieved", "Last retrieved"]] + [
            [s.source_id, str(s.item_count), ", ".join(s.access_basis), ", ".join(s.licence_ids) or "none recorded",
             s.earliest_retrieved_at[:10], s.latest_retrieved_at[:10]] for s in m.acquisition_sources]),
        ("Transformations", [["Producer", "Version", "Kind", "Count"]] + [
            [t.producer, t.producer_version, t.kind, str(t.count)] for t in m.transformation_chain]),
        ("Exclusions", [["Reason", "Count"]] + [[e["reason"], str(e["count"])] for e in m.exclusion_summary]),
        ("Queries run", [["Time", "Query", "Variants"]] + [[q.ts[:19], q.query, ", ".join(q.variants)] for q in m.query_set]),
    ]
    out.append(("Other searches (outside services, candidates by meaning)", [["Time", "Tool", "Query"]] + [
        [s.ts[:19], s.tool, s.query] for s in m.external_searches]))
    uses: dict[tuple[str, str], list[str]] = {}
    for call in m.model_invocations:
        uses.setdefault((call.model, call.purpose), []).append(call.ts)
    out.append(("Models used", [["Model", "Purpose", "Calls", "First", "Last"]] + [
        [model, purpose, str(len(ts)), min(ts)[:10], max(ts)[:10]] for (model, purpose), ts in sorted(uses.items())]))
    out.append(("Model calls", [["Time", "Model", "Profile", "Runs", "Parameters", "Prompt SHA-256"]] + [
        [c.ts[:19], c.model, str(c.parameters.get("profile", "")),
         str(c.parameters.get("location", "undeclared")),
         ", ".join(f"{k}={v}" for k, v in sorted(c.parameters.items()) if k not in ("profile", "location")), c.prompt_sha256]
        for c in m.model_invocations]))
    out.append(("Source criticism", [["Source item", "Aspect", "Assessment", "Source class", "Researcher", "Recorded", "Suggested by model"]] + [
        [e["item_id"], e["field"], e["text"], e.get("source_class", ""), e["actor"], e["ts"][:19],
         e.get("suggested_by_model", "")]
        for e in m.source_criticism]))
    out.append(("Claim graph link reviews", [["Claim", "Relation", "Passage", "Verdict", "Review note", "Researcher", "Reviewed"]] + [
        [e["claim_id"], e["relation"], e["passage"], e["verdict"], e["note"], e["actor"], e["ts"][:19]]
        for e in m.edge_reviews]))
    out.append(("Limitations", list(m.limitations) or ["No warnings from the bias report."]))
    return out


def _is_table(rows: list) -> bool:
    return bool(rows) and isinstance(rows[0], list)


def to_docx(m: MethodsStatement) -> bytes:
    from docx import Document

    def clean(text: str) -> str:  # Word's XML rejects control characters
        return "".join(c for c in text if c in "\t\n" or ord(c) >= 32)

    doc = Document()
    doc.add_heading("Methods statement", 0)
    for heading, rows in sections(m):
        doc.add_heading(heading, 1)
        if not _is_table(rows):
            for line in rows:
                doc.add_paragraph(clean(line))
        elif len(rows) == 1:
            doc.add_paragraph("None.")
        else:
            table = doc.add_table(rows=len(rows), cols=len(rows[0]))
            table.style = "Light Grid Accent 1"
            for i, row in enumerate(rows):
                for j, cell in enumerate(row):
                    table.cell(i, j).text = clean(cell)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def to_html(m: MethodsStatement) -> str:
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8"><title>Methods statement</title>',
             "<style>body{font:11pt/1.45 serif;max-width:48em;margin:2em auto;padding:0 1em}"
             "table{border-collapse:collapse;width:100%}td,th{border:1px solid #999;padding:3px 6px;text-align:left;"
             "vertical-align:top;overflow-wrap:anywhere}</style><h1>Methods statement</h1>"]
    for heading, rows in sections(m):
        parts.append(f"<h2>{escape(heading)}</h2>")
        if not _is_table(rows):
            parts += [f"<p>{escape(line)}</p>" for line in rows]
        elif len(rows) == 1:
            parts.append("<p>None.</p>")
        else:
            head = "".join(f"<th>{escape(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{escape(c)}</td>" for c in row) + "</tr>" for row in rows[1:])
            parts.append(f"<table><tr>{head}</tr>{body}</table>")
    return "".join(parts) + "</html>"
