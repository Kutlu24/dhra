"""A debate record says what it lacks and never who is right."""

import pytest
from fastapi.testclient import TestClient

from dhra.discovery import Record, debates
from dhra.discovery.saved import save
from dhra.repo import DHRARepo
from dhra.web.app import build_app


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path)
    r.ids = []
    for title, author, year, lang in [("A", "Kaya", 2001, "en"), ("B", "Kaya", 2004, "en"), ("C", "Meier", 1950, "de")]:
        record = Record.from_dict({"title": title, "authors": [author], "year": year, "language": lang})
        save(r, record, actor="r")
        r.ids.append(record.record_id)
    return r


def keys(repo):
    return {k for k, _ in debates.debates(repo)[0].observations}


def test_observations_follow_what_is_recorded(repo):
    d = debates.open_debate(repo, "Was the bridge rebuilt?", actor="r")
    for rid in repo.ids[:2]:
        debates.add_position(repo, d, label="yes", record_id=rid, basis="abstract", actor="r")
    assert keys(repo) == {"one_side", "same_author", "unread", "languages", "one_period"}
    item, rep = repo.ingest_text("Nie neu gebaut.", source_id="s")
    debates.add_position(repo, d, label="no", record_id=repo.ids[2], basis="full_text", locator=f"{item},{rep},0,15", actor="r")
    debates.add_position(repo, d, label="no", record_id=repo.ids[0], basis="metadata", actor="r")
    found = keys(repo)
    assert {"same_author", "both_sides", "languages"} <= found and "one_side" not in found and "one_period" not in found
    assert debates.debates(repo)[0].positions["no"][0].quote == "Nie neu gebaut."


def test_web_and_refusals(repo):
    client = TestClient(build_app(repo))
    assert client.post("/debates", data={"question": "Q?"}, follow_redirects=False).status_code == 303
    d = debates.debates(repo)[0].debate_id
    data = {"label": "yes", "record_id": repo.ids[0], "basis": "full_text"}
    assert client.post(f"/debates/{d}/position", data=data).status_code == 400
    assert client.post(f"/debates/{d}/position", data={**data, "basis": "abstract"}, follow_redirects=False).status_code == 303
    assert "Fewer than two positions" in client.get("/debates").text
    with pytest.raises(ValueError):
        debates.add_position(repo, "nope", label="x", record_id=repo.ids[0], basis="abstract", actor="r")
