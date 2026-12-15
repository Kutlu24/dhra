"""Measuring literature discovery (BENCHMARK_PROTOCOL.md, "Literature discovery"). A measurement, not a feature.

Until this has been run with real recordings, no statement about the coverage of Crossref, OpenAlex or DataCite is
made, and no comparison with another platform. Two ways to run it:

* `measure(protocol, recordings_dir)` works offline on recorded provider responses (`record_live` makes them, in a
  separate step that needs the network and the providers' own limits). The same recordings give the same numbers.
* A recording must say which provider, when it was retrieved and which request was made; the provider's version is
  recorded when the provider gives one and "not recorded" otherwise, never invented. A recording marked as a test
  fixture is refused unless the caller says so, and the report then says it is not a measurement.

A provider that answers 429 (quota) stops its own measurement; the report says so and its numbers are marked partial.

Metrics per provider and query: precision@k and recall against the curated DOI list, the share of returned DOIs that
are well-formed, and the duplicate rate before merging. DOI well-formedness is a syntax check; it does not say that the
DOI resolves. Bibliographic accuracy needs curated metadata and is not measured here.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from dhra.discovery.model import clean_doi, deduplicate
from dhra.discovery.providers import PROVIDERS

NOT_RECORDED = "not recorded"


class MeasureError(ValueError):
    pass


def _recording_path(directory: Path, provider: str, query_id: str) -> Path:
    return directory / f"{provider}__{query_id}.json"


def _norm_doi(value: str) -> str:
    return clean_doi(value) or ""


def measure(protocol: dict, recordings_dir: str | Path, *, allow_fixtures: bool = False) -> dict:
    """protocol: {"k": 10, "providers": ["crossref", ...], "queries": [{"id", "query", "curated": [doi, ...]}]}"""
    k = int(protocol.get("k", 10))
    directory = Path(recordings_dir)
    report: dict = {"k": k, "providers": {}, "measurement": True, "notes": []}
    for pid in protocol["providers"]:
        provider = PROVIDERS.get(pid)
        if provider is None:
            raise MeasureError(f"Unknown provider {pid!r}.")
        entry = {"conditions": {}, "queries": {}, "partial": False, "stopped": ""}
        for q in protocol["queries"]:
            path = _recording_path(directory, pid, q["id"])
            if not path.exists():
                entry["queries"][q["id"]] = {"status": "no recording"}
                entry["partial"] = True
                continue
            rec = json.loads(path.read_text(encoding="utf-8"))
            if rec.get("kind") == "test_fixture":
                if not allow_fixtures:
                    raise MeasureError(f"{path.name} is a test fixture, not a recording from the provider.")
                report["measurement"] = False
                report["notes"].append("test fixtures were used: this is not a measurement")
            for need in ("provider", "retrieved_at", "request_url"):
                if not rec.get(need):
                    raise MeasureError(f"{path.name} lacks {need!r}; it cannot be used.")
            entry["conditions"] = {"retrieved_at": rec["retrieved_at"], "provider_version": rec.get("provider_version") or NOT_RECORDED,
                                   "request_limit": f"{provider.entry.rate_limit.requests}/{provider.entry.rate_limit.per_seconds}",
                                   "daily_limit_of_this_installation": provider.daily_limit,
                                   "latency_ms": rec.get("latency_ms") if rec.get("latency_ms") is not None else NOT_RECORDED}
            if rec.get("status") == 429:
                entry["stopped"] = f"quota exceeded at query {q['id']}; the measurement of {pid} stopped"
                entry["partial"] = True
                entry["queries"][q["id"]] = {"status": "quota exceeded"}
                break
            if rec.get("status") != 200:
                entry["queries"][q["id"]] = {"status": f"failed ({rec.get('status')})"}
                entry["partial"] = True
                continue
            records = provider.parse(rec["body"])
            merged = deduplicate(records)
            top = merged[:k]
            curated = {_norm_doi(d) for d in q["curated"]} - {""}
            hits = [r for r in top if _norm_doi(r.doi) in curated]
            found = {_norm_doi(r.doi) for r in merged} & curated
            dois = [r.doi for r in records if r.doi]
            entry["queries"][q["id"]] = {
                "status": "measured", "returned": len(records), "after_merge": len(merged),
                "precision_at_k": round(len(hits) / k, 4), "recall": round(len(found) / len(curated), 4) if curated else NOT_RECORDED,
                "doi_wellformed_rate": round(sum(1 for d in dois if clean_doi(d)) / len(dois), 4) if dois else NOT_RECORDED,
                "duplicate_rate": round(1 - len(merged) / len(records), 4) if records else NOT_RECORDED,
            }
        report["providers"][pid] = entry
    return report


def record_live(protocol: dict, out_dir: str | Path, *, session=None, clock=time.monotonic) -> list[str]:
    """Asks the providers for real and writes one recording per provider and query. Needs the network. Run it as its
    own step; `measure` then works from the files. Stops a provider at its first 429."""
    import requests
    from dhra.discovery.providers import IDENTIFY
    session = session or requests.Session()
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for pid in protocol["providers"]:
        provider = PROVIDERS[pid]
        for q in protocol["queries"]:
            url, params = provider.request(q["query"], "", int(protocol.get("k", 10)))
            started = clock()
            response = session.get(url, params=params, headers={"User-Agent": IDENTIFY}, timeout=20, allow_redirects=False)
            body = response.json() if response.status_code == 200 else {}
            rec = {"provider": pid, "retrieved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                   "request_url": response.url if hasattr(response, "url") else url, "status": response.status_code, "body": body,
                   "latency_ms": int((clock() - started) * 1000), "provider_version": response.headers.get("X-API-Version") or None}
            path = _recording_path(out, pid, q["id"])
            path.write_text(json.dumps(rec, ensure_ascii=False, sort_keys=True), encoding="utf-8")
            written.append(str(path))
            if response.status_code == 429:
                break
            time.sleep(provider.entry.rate_limit.per_seconds / max(provider.entry.rate_limit.requests, 1))
    return written
