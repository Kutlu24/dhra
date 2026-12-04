"""Release evidence must fail closed and retain reviewed findings across scans."""

import csv
import json

from scripts.check_image_gate import main as gate
from scripts.triage_image_findings import main as triage


def _report(version="1", severity="LOW", os_result=True):
    result = {
        "Target": "example (debian 13)", "Class": "os-pkgs", "Type": "debian",
        "Vulnerabilities": [{"VulnerabilityID": "CVE-TEST-1", "PkgName": "sample",
                             "InstalledVersion": version, "Severity": severity, "Status": "affected"}],
    }
    if not os_result:
        result = {"Target": "Python", "Class": "lang-pkgs", "Type": "python-pkg", "Vulnerabilities": []}
    return {"Results": [result]}


def test_image_gate_rejects_missing_os_scan_and_unknown_severity(tmp_path):
    source = tmp_path / "report.json"
    source.write_text(json.dumps(_report(os_result=False)))
    assert gate(str(source)) == 2
    source.write_text(json.dumps(_report(severity="UNKNOWN")))
    assert gate(str(source)) == 1
    source.write_text(json.dumps(_report()))
    assert gate(str(source)) == 0


def test_rescan_keeps_decisions_only_for_identical_finding_evidence(tmp_path):
    source, register = tmp_path / "report.json", tmp_path / "findings.csv"
    source.write_text(json.dumps(_report()))
    assert triage(source, register) == 0
    with register.open(newline="") as handle:
        row = next(csv.DictReader(handle))
    row.update(applicability_review="reviewed", remediation_or_exception="fixed", risk_owner="owner",
               signoff_date="2026-12-04")
    with register.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=row)
        writer.writeheader()
        writer.writerow(row)
    assert triage(source, register) == 0
    with register.open(newline="") as handle:
        assert next(csv.DictReader(handle))["risk_owner"] == "owner"

    source.write_text(json.dumps(_report(version="2")))
    assert triage(source, register) == 0
    with register.open(newline="") as handle:
        changed = next(csv.DictReader(handle))
    assert changed["risk_owner"] == "pending"
    assert changed["signoff_date"] == ""


def test_bad_existing_register_is_never_overwritten(tmp_path):
    source, register = tmp_path / "report.json", tmp_path / "findings.csv"
    source.write_text(json.dumps(_report()))
    register.write_text("invalid,header\nkeep,this\n")
    assert triage(source, register) == 1
    assert register.read_text() == "invalid,header\nkeep,this\n"
