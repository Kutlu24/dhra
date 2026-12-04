"""Fail a release image on critical, high or unknown-severity findings.

Only aggregate counts are printed: raw scanner JSON remains in the CI runner,
not in public logs or artifacts. A risk exception needs an institutional
decision and a separately reviewed release procedure, not an ignore file.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path


def assess(report: dict) -> Counter:
    results = report.get("Results")
    if not isinstance(results, list) or not results:
        raise ValueError("image scan contains no results")
    if not any(isinstance(result, dict) and result.get("Class") == "os-pkgs" and result.get("Type")
               for result in results):
        raise ValueError("image scan contains no OS package result")
    counts: Counter = Counter()
    for result in results:
        if not isinstance(result, dict):
            raise ValueError("image scan contains an invalid result")
        vulnerabilities = result.get("Vulnerabilities") or []
        if not isinstance(vulnerabilities, list):
            raise ValueError("image scan contains an invalid vulnerability list")
        for item in vulnerabilities:
            if not isinstance(item, dict):
                raise ValueError("image scan contains an invalid vulnerability")
            severity = item.get("Severity", "UNKNOWN")
            counts[severity if severity in ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN") else "UNKNOWN"] += 1
    return counts


def main(path: str) -> int:
    try:
        counts = assess(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError, AttributeError) as exc:
        print(f"image scan report unreadable: {type(exc).__name__}")
        return 2
    print("image findings: " + ", ".join(f"{name}={counts[name]}" for name in
          ("CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN")))
    if counts["CRITICAL"] or counts["HIGH"] or counts["UNKNOWN"]:
        print("release image security gate: FAIL; review restricted findings and obtain approved disposition")
        return 1
    print("release image security gate: PASS for critical/high/unknown severity")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
