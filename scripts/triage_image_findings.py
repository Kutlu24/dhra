"""Turn a Trivy image report into one restricted-review row per OS finding.

The CSV is sensitive release evidence. Write it to a restricted location;
never commit it to the public repository. Scanner status is evidence, not a
decision that the application's use of a package is safe.
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

FIELDS = ("vulnerability_id", "package", "installed_version", "severity", "scanner_status", "fixed_version",
          "package_in_image", "applicability_review", "remediation_or_exception", "risk_owner", "signoff_date")


def rows(report: dict) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for result in report.get("Results", []):
        if "debian" not in result.get("Target", "").lower():
            continue
        for item in result.get("Vulnerabilities", []):
            found.append({
                "vulnerability_id": item.get("VulnerabilityID", ""),
                "package": item.get("PkgName", ""),
                "installed_version": item.get("InstalledVersion", ""),
                "severity": item.get("Severity", "UNKNOWN"),
                "scanner_status": item.get("Status", "unknown"),
                "fixed_version": item.get("FixedVersion", ""),
                "package_in_image": "yes",
                "applicability_review": "pending",
                "remediation_or_exception": "pending",
                "risk_owner": "pending",
                "signoff_date": "",
            })
    return sorted(found, key=lambda x: (x["package"], x["vulnerability_id"]))


def main(source: Path, destination: Path) -> int:
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        findings = rows(data)
        if not findings:
            raise ValueError("no Debian findings found; check scanner input")
        with destination.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(findings)
    except (OSError, ValueError, TypeError) as exc:
        print(f"triage generation failed: {type(exc).__name__}")
        return 1
    print(f"{len(findings)} Debian findings recorded for restricted review; no risk exceptions approved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
