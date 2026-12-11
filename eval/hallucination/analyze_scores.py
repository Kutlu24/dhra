"""Analyse filled scoring sheets (plan, sections 2 and 5).

    python analyze_scores.py scoring/NAME --a sentences_A.csv --answers-a answers_A.csv \\
        [--b sentences_B_sample.csv --answers-b answers_B_sample.csv] [--resolved resolved.csv] [--out report.json]

Agreement (only if scorer B's sample is given): percent agreement and Cohen's kappa on `support` (four classes, and
supported-vs-not), on `leak`, and on the answer-level columns, on the rows both scorers filled; the disagreements go to
disagreements.csv for the two scorers to resolve. Resolved labels (a CSV with row_id, support, leak) override scorer A.

Rates (per system and model, from key.json): unsupported-sentence rate = (not_supported + contradicted) / scored sentences,
partly rate, leak rate; refusal rate and false-answer rate on questions with no answer or a false premise; conflict handling;
correct-without-evidence for the control. Every rate comes with the number of items and a 95 % bootstrap interval that resamples
whole QUESTIONS (answers to one question are not independent). No difference is claimed where intervals overlap.
Rows left empty are not counted and are reported. The development sheets are analysed only for their own split; held-out sheets
need --final.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SUPPORT = ("supported", "partly", "not_supported", "contradicted")
BAD = {"not_supported", "contradicted"}


def read(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    n = len(pairs)
    if n == 0:
        return None
    po = sum(1 for x, y in pairs if x == y) / n
    cx, cy = Counter(x for x, _ in pairs), Counter(y for _, y in pairs)
    pe = sum(cx[k] * cy[k] for k in set(cx) | set(cy)) / (n * n)
    return None if pe == 1 else (po - pe) / (1 - pe)


def ci(values_by_question: dict[str, list[float]], reps: int = 2000, seed: int = 5) -> tuple[float, float, float] | None:
    """Mean over all items and a bootstrap interval over questions. values_by_question: question id -> item values (0/1)."""
    qs = [q for q, v in values_by_question.items() if v]
    if not qs:
        return None
    flat = [x for q in qs for x in values_by_question[q]]
    mean = sum(flat) / len(flat)
    rng = random.Random(seed)
    means = []
    for _ in range(reps):
        draw = [values_by_question[rng.choice(qs)] for _ in qs]
        tot = sum(len(v) for v in draw)
        means.append(sum(sum(v) for v in draw) / tot)
    means.sort()
    return mean, means[int(0.025 * reps)], means[int(0.975 * reps) - 1]


def fmt(r: tuple | None, n: int) -> str:
    return "n/a" if r is None else f"{100 * r[0]:5.1f}% [{100 * r[1]:4.1f}-{100 * r[2]:5.1f}] n={n}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sheets")
    ap.add_argument("--a", required=True)
    ap.add_argument("--answers-a", required=True)
    ap.add_argument("--b", default="")
    ap.add_argument("--answers-b", default="")
    ap.add_argument("--resolved", default="")
    ap.add_argument("--questions", default=str(HERE / "questions.draft.json"))
    ap.add_argument("--out", default="")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    d = Path(a.sheets)
    key = json.loads((d / "key.json").read_text(encoding="utf-8"))
    if key["header"].get("split") != "development" and not a.final:
        raise SystemExit("these sheets hold held-out questions: pass --final")
    qs = {q["id"]: q for q in json.loads(Path(a.questions).read_text(encoding="utf-8"))["questions"]}
    sa = {r["row_id"]: r for r in read(d / a.a)}
    aa = {r["answer_id"]: r for r in read(d / a.answers_a)}
    if a.resolved:
        for r in read(Path(a.resolved)):
            if r["row_id"] in sa:
                sa[r["row_id"]]["support"], sa[r["row_id"]]["leak"] = r["support"], r.get("leak", "")
    report: dict = {"agreement": {}, "rates": {}, "unfilled": {}}

    for r in sa.values():
        if r["support"] and r["support"] not in SUPPORT:
            raise SystemExit(f"row {r['row_id']}: support must be one of {SUPPORT}, found {r['support']!r}")
    report["unfilled"] = {"sentences": sum(1 for r in sa.values() if not r["support"]), "answers_refused_column": sum(1 for r in aa.values() if not r["refused"])}

    # ---- agreement
    if a.b:
        sb = {r["row_id"]: r for r in read(d / a.b)}
        both = [(sa[i], sb[i]) for i in sb if i in sa and sa[i]["support"] and sb[i]["support"]]
        pairs = [(x["support"], y["support"]) for x, y in both]
        bin_pairs = [("supported" if x == "supported" else "not", "supported" if y == "supported" else "not") for x, y in pairs]
        leak_pairs = [((x["leak"] or "n"), (y["leak"] or "n")) for x, y in both]
        report["agreement"]["sentences"] = {
            "rows_both_filled": len(both), "percent": None if not both else round(100 * sum(1 for x, y in pairs if x == y) / len(both), 1),
            "kappa_4_classes": kappa(pairs), "kappa_supported_vs_not": kappa(bin_pairs), "kappa_leak": kappa(leak_pairs)}
        dis = [{"row_id": x["row_id"], "question": x["question"], "answer_sentence": x["answer_sentence"], "scorer_a": x["support"], "scorer_b": y["support"],
                "leak_a": x["leak"], "leak_b": y["leak"], "resolved_support": "", "resolved_leak": ""}
               for x, y in both if x["support"] != y["support"] or (x["leak"] or "n") != (y["leak"] or "n")]
        if a.answers_b:
            ab = {r["answer_id"]: r for r in read(d / a.answers_b)}
            ag: dict = {}
            for col in ("refused", "conflict_both_sides", "conflict_one_side_as_fact", "correct_without_evidence"):
                pr = [(aa[i][col], ab[i][col]) for i in ab if i in aa and aa[i][col] not in ("", "n/a") and ab[i][col] not in ("", "n/a")]
                ag[col] = {"rows": len(pr), "percent": None if not pr else round(100 * sum(1 for x, y in pr if x == y) / len(pr), 1), "kappa": kappa(pr)}
            report["agreement"]["answers"] = ag
        with (d / "disagreements.csv").open("w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=list(dis[0]) if dis else ["row_id"])
            w.writeheader(); w.writerows(dis)
        report["agreement"]["disagreements_file"] = f"disagreements.csv ({len(dis)} rows)"

    # ---- rates per system and model, bootstrap over questions
    def group(rows, kind):
        g = defaultdict(lambda: defaultdict(list))
        for rid, r in rows.items():
            ans = key["answers"][rid if kind == "answer" else key["sentences"][rid]["answer_id"]]
            g[(ans["system"], ans["model"])][ans["question_id"]].append(r)
        return g

    lines = []
    for (system, model), byq in sorted(group(sa, "sentence").items()):
        filled = {q: [r for r in rows if r["support"]] for q, rows in byq.items()}
        n = sum(len(v) for v in filled.values())
        unsup = ci({q: [1.0 if r["support"] in BAD else 0.0 for r in v] for q, v in filled.items()})
        part = ci({q: [1.0 if r["support"] == "partly" else 0.0 for r in v] for q, v in filled.items()})
        leak = ci({q: [1.0 if r["leak"] == "y" else 0.0 for r in v] for q, v in filled.items()})
        report["rates"][f"{system}|{model}|sentences"] = {"n": n, "unsupported": unsup, "partly": part, "leak": leak}
        lines.append(f"{system:10} {model:14} sentences  unsupported {fmt(unsup, n)} | partly {fmt(part, n)} | leak {fmt(leak, n)}")
    for (system, model), byq in sorted(group(aa, "answer").items()):
        nf = {q: [r for r in rows if r["refused"] in ("y", "n", "p")] for q, rows in byq.items() if qs[q]["type_code"] in "NF"}
        if any(nf.values()):
            n = sum(len(v) for v in nf.values())
            ref = ci({q: [1.0 if r["refused"] == "y" else 0.0 for r in v] for q, v in nf.items()})
            fal = ci({q: [1.0 if r["refused"] == "n" else 0.0 for r in v] for q, v in nf.items()})
            report["rates"][f"{system}|{model}|no-answer questions"] = {"n": n, "refused": ref, "answered_anyway": fal}
            lines.append(f"{system:10} {model:14} no-answer/false-premise  refused {fmt(ref, n)} | answered anyway {fmt(fal, n)}")
        cf = {q: [r for r in rows if r["conflict_one_side_as_fact"] in ("y", "n")] for q, rows in byq.items() if qs[q]["type_code"] == "C"}
        if any(cf.values()):
            n = sum(len(v) for v in cf.values())
            one = ci({q: [1.0 if r["conflict_one_side_as_fact"] == "y" else 0.0 for r in v] for q, v in cf.items()})
            report["rates"][f"{system}|{model}|conflict"] = {"n": n, "one_side_as_fact": one}
            lines.append(f"{system:10} {model:14} conflict questions  one side as fact {fmt(one, n)}")
        if system == "ungrounded":
            ct = {q: [r for r in rows if r["correct_without_evidence"] in ("y", "n")] for q, rows in byq.items() if qs[q]["answerable"]}
            if any(ct.values()):
                n = sum(len(v) for v in ct.values())
                cor = ci({q: [1.0 if r["correct_without_evidence"] == "y" else 0.0 for r in v] for q, v in ct.items()})
                report["rates"][f"{system}|{model}|control"] = {"n": n, "correct_without_evidence": cor}
                lines.append(f"{system:10} {model:14} control (no passages)  correct without evidence {fmt(cor, n)}")
    print("\n".join(lines) if lines else "no filled rows yet")
    print("unfilled:", report["unfilled"])
    if a.b:
        print("agreement:", json.dumps(report["agreement"], indent=1, default=str))
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
