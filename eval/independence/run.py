"""Strict against legacy independence rule on the controlled traditions
(addendum A2-17.4-6). Writes only what this run measured.

    python eval/independence/run.py [--out FILE]
"""

from __future__ import annotations

import argparse
import itertools
import json
import platform
import random
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean

from dhra.independence import IndependenceVerdict as V
from dhra.independence import cluster_by_descent

HERE = Path(__file__).parent


def measure(dataset: dict, rule: str, threshold: float) -> dict:
    docs = dataset["documents"]
    witness = {d["id"]: d["witness"] for d in docs}
    clusters, verdicts = cluster_by_descent([(d["id"], d["text"]) for d in docs], recall_threshold=threshold, independence_rule=rule)
    of = {m: c.representative for c in clusters for m in c.members}
    found = {i: of.get(i, i) for i in witness}
    dependent = [v for v in verdicts if witness[v.a] == witness[v.b]]
    descent = [v for v in verdicts if v.verdict == V.SHARED_DESCENT]
    precision = [sum(witness[j] == witness[i] for j in witness if found[j] == found[i]) / sum(found[j] == found[i] for j in witness) for i in witness]
    recall = [sum(found[j] == found[i] for j in witness if witness[j] == witness[i]) / sum(witness[j] == witness[i] for j in witness) for i in witness]
    p, r = mean(precision), mean(recall)
    return {
        "descent_precision": sum(witness[v.a] == witness[v.b] for v in descent) / len(descent) if descent else None,
        "descent_recall": sum(v.verdict == V.SHARED_DESCENT for v in dependent) / len(dependent),
        "false_independence_rate": sum(v.verdict == V.INDEPENDENT for v in dependent) / len(dependent),
        "undetermined_rate": sum(v.verdict == V.UNDETERMINED for v in verdicts) / len(verdicts),
        "bcubed_precision": p, "bcubed_recall": r, "bcubed_f1": 2 * p * r / (p + r),
        "witness_count_error": len(set(found.values())) - len(set(witness.values())),
    }


def two_source_claims(dataset: dict, rule: str, threshold: float) -> list[tuple[bool, int]]:
    """For every pair of documents as the support of a claim: (truly one witness, E2 granted without a judgement)."""
    rows = []
    for a, b in itertools.combinations(dataset["documents"], 2):
        _, verdicts = cluster_by_descent([(a["id"], a["text"]), (b["id"], b["text"])], recall_threshold=threshold, independence_rule=rule)
        rows.append((a["witness"] == b["witness"], int(verdicts[0].verdict == V.INDEPENDENT)))
    return rows


def bootstrap(a: list[int], b: list[int], n: int = 2000, seed: int = 1) -> list[float]:
    """95% interval of the paired difference of two rates."""
    rng = random.Random(seed)
    diffs = sorted(mean(a[i] - b[i] for i in (rng.randrange(len(a)) for _ in a)) for _ in range(n))
    return [round(diffs[int(n * 0.025)], 4), round(diffs[int(n * 0.975)], 4)]


def run() -> dict:
    truth = json.loads((HERE / "GROUND_TRUTH.json").read_text(encoding="utf-8"))
    result: dict = {"curve": []}
    for threshold in (0.02, 0.05, 0.08, 0.12, 0.2):
        point = {"recall_threshold": threshold}
        paired = {}
        for rule in ("strict", "legacy"):
            per = {d["name"]: measure(d, rule, threshold) for d in truth["datasets"]}
            claims = [row for d in truth["datasets"] for row in two_source_claims(d, rule, threshold)]
            paired[rule] = [granted for same, granted in claims if same]
            point[rule] = {"datasets": per, "false_e2_rate": round(mean(paired[rule]), 4), "dependent_claims": len(paired[rule])}
        point["false_e2_legacy_minus_strict_ci95"] = bootstrap(paired["legacy"], paired["strict"])
        result["curve"].append(point)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=HERE, capture_output=True, text=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "status", "--porcelain", "--", "../../src", "."], cwd=HERE, capture_output=True, text=True).stdout.strip())
    result["run"] = {"at": datetime.now(timezone.utc).isoformat(), "commit": commit, "uncommitted_changes": dirty,
                     "python": platform.python_version(), "ground_truth_version": truth["version"], "kind": truth["kind"]}
    return result


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--out", type=Path)
    options = args.parse_args()
    result = run()
    out = options.out or HERE / "results" / f"run-{result['run']['at'][:19].replace(':', '')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise SystemExit(f"{out} exists; results are never overwritten")
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    for point in result["curve"]:
        print(point["recall_threshold"], "false-E2 strict", point["strict"]["false_e2_rate"], "legacy", point["legacy"]["false_e2_rate"],
              "CI", point["false_e2_legacy_minus_strict_ci95"])
    print(out)
