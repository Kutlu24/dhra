#!/usr/bin/env python3
"""Read-only, unauthenticated staging smoke check. No credentials or user data."""

import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="Explicit staging origin, e.g. https://staging.example.org")
    args = parser.parse_args()
    url = urllib.parse.urlsplit(args.base_url)
    if url.scheme not in ("http", "https") or not url.netloc or url.path not in ("", "/") or url.query or url.fragment:
        parser.error("base_url must be a bare HTTP(S) origin")
    origin = f"{url.scheme}://{url.netloc}"
    results = []
    for path, expected in (("/healthz", 200), ("/login", 200), ("/robots.txt", 200)):
        try:
            with urllib.request.urlopen(origin + path, timeout=5) as response:
                body = response.read(4096)
                status = response.status
                content_type = response.headers.get("Content-Type", "")
            ok = status == expected
            if path == "/healthz":
                ok = ok and content_type.startswith("application/json") and json.loads(body) == {"status": "ok"}
            results.append({"path": path, "status": status, "pass": ok})
        except (urllib.error.URLError, ValueError, json.JSONDecodeError) as exc:
            results.append({"path": path, "pass": False, "error": type(exc).__name__})
    print(json.dumps({"origin": origin, "checks": results, "pass": all(r["pass"] for r in results)}))
    return 0 if all(r["pass"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
