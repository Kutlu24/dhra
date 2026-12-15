"""A local text package for tools such as Voyant: one plain-text file per source and one metadata CSV.

FORMAT NOT VERIFIED: the accepted formats and column names of Voyant Tools were not checked against its documentation
(no network in the build). UTF-8 text files and a CSV with a header row are used; adjust the column names to the tool
once its documentation has been read. The package is made on this machine and is never sent anywhere.

What goes in: the latest transcription of each source that is part of the current corpus and is not locked by a
classification. What stays out: model output, translations, catalogue records and drafts (none of them is a
transcription), excluded sources, locked sources (counted in the report), and erased sources (their events are gone;
`purge_erased` also removes files made earlier). Unknown quality is written as "not recorded", never as a fact.
The same store gives byte-identical files: no time, no random id.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from dhra import labels
from dhra.repo import DHRARepo

NOT_RECORDED = "not recorded"
MANIFEST = "package.json"
REGISTRY = "voyant_packages.json"
_FIELDS = ("creator", "date", "place")


def _safe(value: str) -> str:
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r")) else value


def _assertion(projection, item_id: str, predicate: str) -> str:
    preferred = projection.assertion_preferences.get((item_id, predicate))
    ids = [preferred] if preferred else [a for a in projection.assertions_by_item.get(item_id, []) if projection.assertions[a].predicate == predicate]
    return projection.assertions[sorted(ids)[0]].value if ids else NOT_RECORDED


def _register(repo: DHRARepo, out: Path) -> None:
    path = repo.root / REGISTRY
    known = json.loads(path.read_text()) if path.exists() else []
    if str(out) not in known:
        path.write_text(json.dumps(sorted(known + [str(out)])))


def export_texts(repo: DHRARepo, out_dir: str | Path) -> dict:
    out = Path(out_dir)
    (out / "texts").mkdir(parents=True, exist_ok=True)
    projection = repo.projection()
    locked = labels.locked_items(repo)
    rows, withheld, written = [], 0, []
    for item_id in sorted(projection.items):
        if item_id in projection.active_exclusions:
            continue
        transcriptions = [projection.representations[r] for r in projection.reps_by_item.get(item_id, [])
                          if projection.representations[r].kind == "transcription"]
        if not transcriptions:
            continue
        if item_id in locked:
            withheld += 1
            continue
        rep = transcriptions[-1]
        (out / "texts" / f"{item_id}.txt").write_bytes(rep.text.encode("utf-8"))
        written.append(item_id)
        q = rep.quality
        item = projection.items[item_id]
        rows.append([item_id, rep.rep_id, item.acquisition.source_id, item.acquisition.original_reference or NOT_RECORDED,
                     "marked in text" if "\f" in rep.text else NOT_RECORDED, f"{rep.producer} {rep.producer_version}",
                     *(_assertion(projection, item_id, f) for f in _FIELDS),
                     NOT_RECORDED if q is None or q.mean_char_confidence is None else f"{q.mean_char_confidence:.3f}",
                     NOT_RECORDED if q is None else ("yes" if q.manually_corrected else "no")])
    buffer = io.StringIO()
    w = csv.writer(buffer, lineterminator="\n")
    w.writerow(["item_id", "rep_id", "source_id", "source_location", "page_information", "source_version", *_FIELDS,
                "ocr_confidence", "manually_corrected"])
    w.writerows([[_safe(c) for c in row] for row in rows])
    (out / "metadata.csv").write_bytes(buffer.getvalue().encode("utf-8"))
    (out / MANIFEST).write_text(json.dumps({"items": written}, sort_keys=True))
    for stale in (out / "texts").glob("*.txt"):  # a file for a source no longer in this package
        if stale.stem not in written:
            stale.unlink()
    _register(repo, out)
    return {"documents": len(written), "withheld_restricted": withheld, "format_verified": False}


def purge_erased(repo: DHRARepo) -> int:
    """Removes, from every package made from this store, the files of sources that no longer exist. Returns how many."""
    path = repo.root / REGISTRY
    if not path.exists():
        return 0
    items = set(repo.projection().items)
    removed = 0
    for directory in json.loads(path.read_text()):
        out = Path(directory)
        manifest = out / MANIFEST
        if not manifest.exists():
            continue
        kept = []
        for item_id in json.loads(manifest.read_text())["items"]:
            if item_id in items:
                kept.append(item_id)
            else:
                (out / "texts" / f"{item_id}.txt").unlink(missing_ok=True)
                removed += 1
        manifest.write_text(json.dumps({"items": kept}, sort_keys=True))
        meta = out / "metadata.csv"
        if meta.exists() and removed:
            lines = meta.read_text(encoding="utf-8").splitlines(keepends=True)
            meta.write_text("".join(l for i, l in enumerate(lines) if i == 0 or l.split(",", 1)[0] in set(kept)), encoding="utf-8")
    return removed
