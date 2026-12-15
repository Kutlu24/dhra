"""M: the measurement works offline on recordings, carries its conditions, and stops at a quota. Fixtures are not measurements."""

import json

import pytest

from dhra.discovery.measure import MeasureError, NOT_RECORDED, measure, record_live

PROTOCOL = {"k": 3, "providers": ["crossref"], "queries": [
    {"id": "q1", "query": "tokat bridge", "curated": ["10.1000/aaa", "10.1000/bbb", "10.1000/zzz"]},
    {"id": "q2", "query": "amasya mill", "curated": ["10.1000/ccc"]}]}


def item(doi, title):
    return {"DOI": doi, "title": [title], "issued": {"date-parts": [[1999]]}, "type": "journal-article", "author": [{"given": "A", "family": "Kaya"}]}


def recording(path, query_id, items, *, status=200, kind="test_fixture", **more):
    rec = {"kind": kind, "provider": "crossref", "retrieved_at": "2026-12-15T10:00:00+00:00", "request_url": "https://example.test/works",
           "status": status, "body": {"message": {"items": items}}, **more}
    (path / f"crossref__{query_id}.json").write_text(json.dumps(rec))


@pytest.fixture
def rec_dir(tmp_path):
    d = tmp_path / "rec"
    d.mkdir()
    recording(d, "q1", [item("10.1000/aaa", "One"), item("10.1000/xxx", "Two"), item("10.1000/bbb", "Three"), item("10.1000/aaa", "One again")])
    recording(d, "q2", [item("10.1000/ccc", "Four")], provider_version="v1")
    return d


def test_a_fixture_is_refused_as_a_measurement_and_allowed_only_with_its_label(rec_dir):
    with pytest.raises(MeasureError, match="test fixture"):
        measure(PROTOCOL, rec_dir)
    report = measure(PROTOCOL, rec_dir, allow_fixtures=True)
    assert report["measurement"] is False and "not a measurement" in report["notes"][0]


def test_metrics_and_conditions_are_reported_with_date_and_version_never_invented(rec_dir):
    report = measure(PROTOCOL, rec_dir, allow_fixtures=True)["providers"]["crossref"]
    q1, q2 = report["queries"]["q1"], report["queries"]["q2"]
    assert q1["returned"] == 4 and q1["after_merge"] == 3 and q1["duplicate_rate"] == 0.25
    assert q1["precision_at_k"] == round(2 / 3, 4) and q1["recall"] == round(2 / 3, 4) and q1["doi_wellformed_rate"] == 1.0
    assert q2["precision_at_k"] == round(1 / 3, 4) and q2["recall"] == 1.0
    assert report["conditions"]["retrieved_at"] == "2026-12-15T10:00:00+00:00"
    assert report["conditions"]["provider_version"] == "v1"  # the last recording read carried one
    assert measure(PROTOCOL, rec_dir, allow_fixtures=True)["providers"]["crossref"]["queries"]["q1"]["recall"] == q1["recall"]


def test_offline_runs_give_identical_results(rec_dir):
    assert measure(PROTOCOL, rec_dir, allow_fixtures=True) == measure(PROTOCOL, rec_dir, allow_fixtures=True)


def test_a_missing_version_is_not_recorded_rather_than_made_up(rec_dir):
    recording(rec_dir, "q2", [item("10.1000/ccc", "Four")])
    assert measure(PROTOCOL, rec_dir, allow_fixtures=True)["providers"]["crossref"]["conditions"]["provider_version"] == NOT_RECORDED


def test_a_recording_without_a_date_cannot_be_used(rec_dir):
    path = rec_dir / "crossref__q1.json"
    rec = json.loads(path.read_text())
    del rec["retrieved_at"]
    path.write_text(json.dumps(rec))
    with pytest.raises(MeasureError, match="retrieved_at"):
        measure(PROTOCOL, rec_dir, allow_fixtures=True)


def test_a_quota_answer_stops_the_provider_and_the_report_says_so(rec_dir):
    recording(rec_dir, "q1", [], status=429)
    entry = measure(PROTOCOL, rec_dir, allow_fixtures=True)["providers"]["crossref"]
    assert entry["partial"] is True and "quota exceeded at query q1" in entry["stopped"]
    assert "q2" not in entry["queries"] and entry["queries"]["q1"]["status"] == "quota exceeded"


def test_a_missing_recording_is_reported_not_filled_in(rec_dir):
    (rec_dir / "crossref__q2.json").unlink()
    entry = measure(PROTOCOL, rec_dir, allow_fixtures=True)["providers"]["crossref"]
    assert entry["queries"]["q2"] == {"status": "no recording"} and entry["partial"] is True


def test_live_recording_is_a_separate_step_that_stops_at_the_first_quota_answer(tmp_path, monkeypatch):
    monkeypatch.setattr("dhra.discovery.measure.time.sleep", lambda s: None)

    class Response:
        def __init__(self, status):
            self.status_code, self.url, self.headers = status, "https://example.test/x", {}
            self._status = status

        def json(self):
            return {"message": {"items": []}}

    class Session:
        def __init__(self):
            self.calls = 0

        def get(self, url, **kw):
            self.calls += 1
            return Response(429 if self.calls == 1 else 200)

    session = Session()
    written = record_live(PROTOCOL, tmp_path / "live", session=session)
    assert len(written) == 1 and session.calls == 1
    rec = json.loads(open(written[0]).read())
    assert rec["status"] == 429 and rec["provider"] == "crossref" and rec["retrieved_at"] and "kind" not in rec
