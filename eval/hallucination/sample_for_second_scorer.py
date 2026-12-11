"""Draw a stratified random sample of the scoring rows for the second scorer (plan, section 5, step 5).

    python sample_for_second_scorer.py scoring/NAME [--sentences 100] [--answers 40] [--seed 11] [--scorer B]

Scorer A fills every row; scorer B fills only the sample, so that agreement can be measured without a second full pass.
Writes, in the scoring directory:
  sentences_<scorer>_sample.csv, answers_<scorer>_sample.csv   the sampled rows, in the order of the full sheets
  sample_index.json                                            the row ids drawn, the seed and the strata
The sample is stratified by system and question type (read from key.json and the questions file, never shown to the scorer),
proportional to size, with at least one row in every stratum that has any. Sentences are drawn independently of one another;
sentences of one answer are not independent, so the agreement figures are about rows, not about answers.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def allocate(sizes: dict, total: int) -> dict:
    """Proportional allocation by largest remainder, at least 1 per non-empty stratum (as far as `total` allows)."""
    n = sum(sizes.values())
    total = min(total, n)
    quota = {k: max(1, int(total * v / n)) for k, v in sizes.items() if v}
    quota = {k: min(q, sizes[k]) for k, q in quota.items()}
    order = sorted(sizes, key=lambda k: -(total * sizes[k] / n - int(total * sizes[k] / n)))
    i = 0
    while sum(quota.values()) < total and i < 10 * len(order):
        k = order[i % len(order)]
        if quota.get(k, 0) < sizes[k]:
            quota[k] = quota.get(k, 0) + 1
        i += 1
    while sum(quota.values()) > total:  # the minimum of 1 can overshoot: take from the largest strata
        k = max(quota, key=lambda k: quota[k])
        if quota[k] <= 1:
            break
        quota[k] -= 1
    return quota


def read(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        rd = csv.DictReader(fh)
        return list(rd.fieldnames or []), list(rd)


def write(path: Path, cols: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sheets")
    ap.add_argument("--questions", default=str(HERE / "questions.draft.json"))
    ap.add_argument("--sentences", type=int, default=100)
    ap.add_argument("--answers", type=int, default=40)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--scorer", default="B")
    a = ap.parse_args()
    d = Path(a.sheets)
    if (d / "sample_index.json").exists():
        raise SystemExit("a sample has already been drawn for these sheets; it is never redrawn")
    key = json.loads((d / "key.json").read_text(encoding="utf-8"))
    qs = {q["id"]: q for q in json.loads(Path(a.questions).read_text(encoding="utf-8"))["questions"]}
    rng = random.Random(a.seed)

    def stratum_of_answer(aid: str) -> tuple:
        k = key["answers"][aid]
        return (k["system"], qs[k["question_id"]]["type_code"])

    out: dict = {"seed": a.seed, "scorer": a.scorer, "sentences": [], "answers": []}
    for name, n, id_col, id_to_answer in (
        ("sentences", a.sentences, "row_id", lambda rid: key["sentences"][rid]["answer_id"]),
        ("answers", a.answers, "answer_id", lambda aid: aid),
    ):
        cols, rows = read(d / f"{name}_{a.scorer}.csv")
        groups: dict = defaultdict(list)
        for r in rows:
            groups[stratum_of_answer(id_to_answer(r[id_col]))].append(r[id_col])
        sizes = {k: len(v) for k, v in groups.items()}
        quota = allocate(sizes, n)
        chosen: set[str] = set()
        for k in sorted(groups):
            ids = sorted(groups[k])
            rng.shuffle(ids)
            chosen |= set(ids[:quota.get(k, 0)])
        sample = [r for r in rows if r[id_col] in chosen]  # the order of the full sheet
        write(d / f"{name}_{a.scorer}_sample.csv", cols, sample)
        out[name] = [r[id_col] for r in sample]
        out[f"{name}_strata"] = {"/".join(k): {"rows": sizes[k], "sampled": quota.get(k, 0)} for k in sorted(sizes)}
        print(f"{name}: {len(sample)} of {len(rows)} rows, {len(groups)} strata")
    (d / "sample_index.json").write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", d / "sample_index.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
