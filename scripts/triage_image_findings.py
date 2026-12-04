"""Turn a Trivy image report into one restricted-review row per OS finding.

The CSV is sensitive release evidence. Write it to a restricted location;
never commit it to the public repository. Scanner status is evidence, not a
decision that the application's use of a package is safe.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
from pathlib import Path

FIELDS = ("vulnerability_id", "package", "installed_version", "severity", "scanner_status", "fixed_version",
          "package_in_image", "applicability_review", "remediation_or_exception", "risk_owner", "signoff_date")
FINGERPRINT = ("vulnerability_id", "package", "installed_version", "severity", "scanner_status", "fixed_version")
DECISIONS = ("applicability_review", "remediation_or_exception", "risk_owner", "signoff_date")


def _fingerprint(row: dict[str, str]) -> tuple[str, ...]:
    return tuple(row[field] for field in FINGERPRINT)


def previous_decisions(destination: Path) -> dict[tuple[str, ...], dict[str, str]]:
    """Retain decisions only when all scanner evidence for a finding is unchanged."""
    if not destination.exists():
        return {}
    with destination.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or not set(FIELDS).issubset(reader.fieldnames):
            raise ValueError("existing finding register has missing columns")
        previous: dict[tuple[str, ...], dict[str, str]] = {}
        for row in reader:
            key = _fingerprint(row)
            if key in previous:
                raise ValueError("existing finding register has duplicate findings")
            previous[key] = {field: row[field] for field in DECISIONS}
    return previous


def rows(report: dict, previous: dict[tuple[str, ...], dict[str, str]] | None = None) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    for result in report.get("Results", []):
        if "debian" not in result.get("Target", "").lower():
            continue
        for item in result.get("Vulnerabilities", []):
            row = {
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
            }
            if previous and (decisions := previous.get(_fingerprint(row))):
                row.update(decisions)
            found.append(row)
    return sorted(found, key=lambda x: (x["package"], x["vulnerability_id"]))


def main(source: Path, destination: Path) -> int:
    temporary: Path | None = None
    try:
        data = json.loads(source.read_text(encoding="utf-8"))
        findings = rows(data, previous_decisions(destination))
        if not findings:
            raise ValueError("no Debian findings found; check scanner input")
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="", dir=destination.parent,
                                         prefix=f".{destination.name}.", delete=False) as handle:
            temporary = Path(handle.name)
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(findings)
        os.replace(temporary, destination)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        print(f"triage generation failed: {type(exc).__name__}")
        return 1
    print(f"{len(findings)} Debian findings recorded for restricted review; no risk exceptions approved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1]), Path(sys.argv[2])))
