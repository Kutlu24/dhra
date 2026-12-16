"""A researcher records what a source is; the role is shown with its passages and changes nothing else."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from dhra import source_roles
from dhra.repo import DHRARepo
from dhra.web.app import build_app


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


def test_the_latest_role_stands_and_an_empty_one_takes_it_back(repo):
    item, rep = repo.ingest_text("The vizier was dismissed for eating too much.", source_id="almanac")
    assert source_roles.roles(repo) == {}
    source_roles.set_role(repo, item_id=item, role="satire", note="comic almanac", actor="anna")
    assert source_roles.roles(repo)[item].role == "satire" and source_roles.roles(repo)[item].note == "comic almanac"
    source_roles.set_role(repo, item_id=item, role="transcription", actor="anna")
    assert source_roles.roles(repo)[item].role == "transcription"
    source_roles.set_role(repo, item_id=item, role="", actor="anna")
    assert source_roles.roles(repo) == {}


def test_an_unknown_role_or_source_is_refused(repo):
    item, _ = repo.ingest_text("Some text here.", source_id="s")
    with pytest.raises(ValueError):
        source_roles.set_role(repo, item_id=item, role="eyewitness", actor="a")
    with pytest.raises(ValueError):
        source_roles.set_role(repo, item_id="nope", role="satire", actor="a")


def test_the_role_shows_on_the_passage_page_and_in_chat_cards_and_leaves_evidence_alone(repo):
    item, rep = repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="s")
    client = TestClient(build_app(repo), follow_redirects=False)
    back = f"/locator/{item}/{rep}/0/41"
    assert "No role recorded" in client.get(back).text
    done = client.post("/source-role", data={"item_id": item, "role": "repeated_report", "note": "copies the gazette", "back": back})
    assert done.status_code == 303 and done.headers["location"] == back
    page = client.get(back).text
    assert "Repeats another report" in page and "copies the gazette" in page
    assert client.get("/evidence?q=bridge").text.count("Evidence (1)") == 1  # still found, still counted
    assert client.post("/source-role", data={"item_id": item, "role": "satire", "back": "https://evil.example/"}).headers["location"] == "/"
    assert client.post("/source-role", data={"item_id": item, "role": "bogus"}).status_code == 400


def test_erasing_a_source_removes_its_role(repo):
    from dhra.erasure import erase_item

    item, _ = repo.ingest_text("A text to erase later.", source_id="s")
    source_roles.set_role(repo, item_id=item, role="satire", note="remove me", actor="a")
    erase_item(repo, item_id=item, actor="a")
    assert source_roles.roles(repo) == {}
    assert "remove me" not in "".join(str(e) for e in repo.events.read_all())


def test_the_role_shows_on_the_evidence_card_in_chat(repo, monkeypatch):
    for var in ("DHRA_GLM_BASE_URL", "DHRA_GLM_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    item, _ = repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="almanac")
    source_roles.set_role(repo, item_id=item, role="satire", actor="a")
    page = TestClient(build_app(repo)).post("/chat", data={"message": "bridge at Tokat", "history_json": "[]"}).text
    assert "Tokat was repaired" in page and 'class="source-role"' in page and ">Satire<" in page


def test_the_role_shows_on_the_claim_page_next_to_the_passage_it_cites(repo):
    from dhra.models import Locator

    item, rep = repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="almanac")
    repo.assess_claim(claim_id="bridge", claim_text="The bridge was repaired in 1849.", supporting=[Locator(item, rep, 0, 41)])
    client = TestClient(build_app(repo))
    assert 'class="source-role"' not in client.get("/claims/bridge").text
    source_roles.set_role(repo, item_id=item, role="secondary_summary", actor="a")
    page = client.get("/claims/bridge").text
    assert 'class="source-role"' in page and "Secondary summary" in page


def test_chat_says_when_an_answer_rests_only_on_sources_with_a_recorded_role(repo, monkeypatch):
    import requests

    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://glm.example.org/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "secret")
    item, rep = repo.ingest_text("The bridge at Tokat was repaired in 1849.", source_id="almanac")
    text = f"The bridge at Tokat was repaired in 1849 [{item}/{rep}:0-41]."

    class _Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": text}}]}

    monkeypatch.setattr(requests.Session, "post", lambda self, *a, **kw: _Resp())
    client = TestClient(build_app(repo))
    ask = lambda: client.post("/chat", data={"message": "Was the bridge at Tokat repaired?", "history_json": "[]"}).text
    assert "no first-hand support" not in ask()
    source_roles.set_role(repo, item_id=item, role="satire", actor="a")
    page = ask()
    assert "no first-hand support" in page and "Satire" in page
