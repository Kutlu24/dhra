"""A structured extraction table: one row per source, one column per thing the researcher wants to take from it.

Rules:
* A cell is a value bound to a source place (item, representation, character range) that resolves. A value without a
  place is refused.
* An empty cell is "not recorded"; no value is guessed.
* A model may propose a value. A proposal is marked as such and is not exported until a person approves it.
* Columns of kind "date" are checked by a deterministic rule (ISO year, year-month or date); a model does not stand in
  for that check.
* The CSV export leaves out sources that are locked by classification, never writes a proposal that is not approved,
  and neutralises cells that a spreadsheet would read as a formula. Erasing a source removes its cells with it.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date

from dhra import labels
from dhra.models import Locator
from dhra.repo import DHRARepo

KINDS = ("text", "date")
NOT_RECORDED = "not recorded"
_ISO = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")
MAX_VALUE = 500


def define(repo: DHRARepo, columns: dict[str, str], *, actor: str) -> None:
    """{column name: kind}. Defining again replaces the columns; cells of columns that remain are kept."""
    if not columns or any(not n.strip() or k not in KINDS for n, k in columns.items()):
        raise ValueError(f"A table needs named columns of kind {', '.join(KINDS)}.")
    repo.events.append("table.defined", columns={n.strip(): k for n, k in columns.items()}, actor=actor)


def columns(repo: DHRARepo) -> dict[str, str]:
    found: dict[str, str] = {}
    for e in repo.events.read_all():
        if e["type"] == "table.defined":
            found = dict(e["columns"])
    return found


def valid_date(value: str) -> bool:
    m = _ISO.match(value.strip())
    if not m:
        return False
    year, month, day = int(m[1]), int(m[2] or 1), int(m[3] or 1)
    try:
        date(year, month, day)
    except ValueError:
        return False
    return year >= 1


def set_cell(repo: DHRARepo, *, item_id: str, column: str, value: str, locator: Locator, actor: str, proposed_by_model: bool = False) -> str:
    kind = columns(repo).get(column)
    if kind is None:
        raise ValueError("No such column.")
    value = value.strip()
    if not value or len(value) > MAX_VALUE:
        raise ValueError(f"A value is 1 to {MAX_VALUE} characters; leave the cell empty if nothing is recorded.")
    if locator is None or locator.item_id != item_id:
        raise ValueError("A cell needs a source place in the same source.")
    repo.resolve(locator)  # a place that does not resolve refuses the value
    if kind == "date" and not valid_date(value):
        raise ValueError("A date column takes YYYY, YYYY-MM or YYYY-MM-DD.")
    cell_id = f"{item_id}:{column}"
    repo.events.append("table.cell_set", cell_id=cell_id, item_id=item_id, column=column, value=value,
                       locator={"item_id": locator.item_id, "rep_id": locator.rep_id, "start": locator.start, "end": locator.end},
                       origin="model_proposal" if proposed_by_model else "researcher", actor=actor)
    return cell_id


def approve_cell(repo: DHRARepo, cell_id: str, *, actor: str) -> None:
    cell = cells(repo).get(cell_id)
    if cell is None:
        raise ValueError("No such cell.")
    if cell["origin"] != "model_proposal":
        raise ValueError("Only a model's proposal needs approval.")
    repo.events.append("table.cell_approved", cell_id=cell_id, set_seq=cell["seq"], actor=actor)


def cells(repo: DHRARepo) -> dict[str, dict]:
    """The latest value of each cell; `approved_by` is set only if a person approved that very value."""
    found: dict[str, dict] = {}
    for e in repo.events.read_all():
        if e["type"] == "table.cell_set":
            found[e["cell_id"]] = {"item_id": e["item_id"], "column": e["column"], "value": e["value"], "locator": e["locator"],
                                   "origin": e["origin"], "actor": e["actor"], "seq": e["seq"], "approved_by": None}
        elif e["type"] == "table.cell_approved" and e["cell_id"] in found and found[e["cell_id"]]["seq"] == e["set_seq"]:
            found[e["cell_id"]]["approved_by"] = e["actor"]
    return found


def rows(repo: DHRARepo) -> list[dict]:
    """Every source with a cell, in id order; each column holds the cell or None (shown as "not recorded")."""
    cols, found = columns(repo), cells(repo)
    items = sorted({c["item_id"] for c in found.values()} & set(repo.projection().items))
    return [{"item_id": i, **{n: found.get(f"{i}:{n}") for n in cols}} for i in items]


def _safe(value: str) -> str:
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def export_csv(repo: DHRARepo) -> str:
    cols = columns(repo)
    locked = labels.locked_items(repo)
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["item_id"] + [x for n in cols for x in (n, f"{n}_source", f"{n}_origin")])
    for row in rows(repo):
        if row["item_id"] in locked:
            continue
        line = [row["item_id"]]
        for n in cols:
            c = row[n]
            if c is None or (c["origin"] == "model_proposal" and not c["approved_by"]):
                line += [NOT_RECORDED, "", ""]  # an unapproved proposal is not exported
            else:
                l = c["locator"]
                origin = "researcher" if c["origin"] == "researcher" else f"model proposal, approved by {c['approved_by']}"
                line += [_safe(c["value"]), f"{l['item_id']}/{l['rep_id']}:{l['start']}-{l['end']}", _safe(origin)]
        w.writerow(line)
    return out.getvalue()
