#!/usr/bin/env python3
"""Count sanitized DHRA security events from Docker logs piped on stdin.

Return 1 when the configured threshold is reached so a VM monitoring system
can alert. Raw log lines, account names, addresses and research text are never
printed by this command.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter


def count_events(lines: list[str]) -> Counter:
    counts: Counter = Counter()
    for line in lines:
        start, end = line.find('{"event"'), line.rfind("}")
        if start < 0 or end <= start:
            continue
        try:
            data = json.loads(line[start:end + 1])
        except ValueError:
            continue
        if data.get("event") == "login_failed":
            counts["login_failed"] += 1
        elif data.get("event") == "request_denied" and data.get("status") in (401, 403, 413, 421, 429):
            counts["request_denied"] += 1
    return counts


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--threshold", type=int, default=20, help="alert at this many events (default 20)")
    args = parser.parse_args()
    if args.threshold < 1:
        parser.error("threshold must be positive")
    counts = count_events(sys.stdin.readlines())
    total = sum(counts.values())
    print(f"security events: login_failed={counts['login_failed']} request_denied={counts['request_denied']}")
    if total >= args.threshold:
        print("security event threshold reached")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
