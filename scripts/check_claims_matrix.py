"""Every implementation statement of the manuscript points to code and a test
that exist (addendum A2-26). The test suite runs this, so CI does."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ROW = re.compile(r"^\|(?P<claim>[^|]+)\| `(?P<file>[^`:]+)::(?P<symbol>\w+)` \| `(?P<test>[^`:]+)::(?P<name>\w+)` \|$")


def problems(matrix: Path = ROOT / "docs/publication/CLAIMS_MATRIX.md") -> list[str]:
    found, rows = [], 0
    for line in matrix.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|") or line.startswith(("| Statement", "|---")):
            continue
        match = ROW.match(line)
        if not match:
            found.append(f"unreadable row: {line}")
            continue
        rows += 1
        for path, name, kind in ((match["file"], match["symbol"], r"(?:def|class) "), (match["test"], match["name"], "def ")):
            source = ROOT / path
            if not source.is_file() or not re.search(kind + name + r"\b", source.read_text(encoding="utf-8")):
                found.append(f"{path}::{name} is missing")
    return found or ([] if rows else ["the matrix is empty"])


if __name__ == "__main__":
    issues = problems()
    print("\n".join(issues) or "claims matrix: all references exist")
    sys.exit(bool(issues))
