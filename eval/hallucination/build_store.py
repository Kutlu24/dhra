"""Build the evaluation store from eval/hallucination/corpus (docs/evaluation/HALLUCINATION_EVAL_PLAN.md).
Usage: build_store.py STORE_DIR   (STORE_DIR must not exist). Writes MANIFEST.json beside the corpus files."""
from __future__ import annotations
import hashlib, json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from dhra.repo import DHRARepo  # noqa: E402

CORPUS = Path(__file__).resolve().parent / "corpus"

def main(store: str) -> None:
    if Path(store).exists():
        raise SystemExit("store directory already exists")
    repo = DHRARepo(Path(store))
    manifest = []
    for txt in sorted(CORPUS.glob("*.txt")):
        meta = json.loads(txt.with_suffix(".json").read_text(encoding="utf-8"))
        text = txt.read_text(encoding="utf-8")
        assert hashlib.sha256(text.encode()).hexdigest() == meta["sha256"], f"{txt.name}: text differs from its recorded hash"
        item_id, rep_id = repo.ingest_text(
            text, source_id=txt.stem, access_basis="public_domain", licence_id=None,
            redistributable=True, original_reference=meta.get("url", ""))
        manifest.append({"file": txt.name, "set": meta["set"], "item_id": item_id, "rep_id": rep_id, "sha256": meta["sha256"], "words": meta["words"]})
    (CORPUS / "MANIFEST.json").write_text(json.dumps({"files": manifest}, indent=2) + "\n", encoding="utf-8")
    print(len(manifest), "files")

if __name__ == "__main__":
    main(sys.argv[1])
