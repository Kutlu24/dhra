"""The screens for flow, miss audit, extraction table, citation support, text package and screening suggestions."""

import io
import zipfile

import pytest
from fastapi.testclient import TestClient

from dhra.discovery import Record
from dhra.discovery.saved import save
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.web.app import build_app

TEXT = "Grain prices rose sharply in Tokat during the spring of 1649."


@pytest.fixture
def repo(tmp_path):
    r = DHRARepo(tmp_path / "s")
    r.item, rep = r.ingest_text(TEXT, source_id="s")
    r.place = f"{r.item},{rep},0,{len(TEXT)}"
    return r


@pytest.fixture
def client(repo):
    return TestClient(build_app(repo))


@pytest.mark.parametrize("path", ["/flow", "/missed?q=prices", "/table", "/support", "/review"])
@pytest.mark.parametrize("lang", ["en", "de", "fr", "it"])
def test_every_screen_opens_in_every_language_without_untranslated_keys(client, path, lang):
    import re
    client.cookies.set("dhra_lang", lang)
    page = client.get(path)
    assert page.status_code == 200
    assert not re.findall(r"(?<![/\w.])(?:flow|missed|table|support|review|nav|compare)\.[a-z_]+\b", page.text)


def test_the_flow_screen_shows_counts_steps_and_the_package_link(repo, client):
    page = client.get("/flow").text
    assert "Identified" in page and "/flow/texts.zip" in page and "waiting" in page


def test_the_text_package_is_a_zip_with_the_text_and_a_metadata_table(repo, client):
    got = client.get("/flow/texts.zip")
    assert got.status_code == 200 and got.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(got.content)).namelist()
    assert f"texts/{repo.item}.txt" in names and "metadata.csv" in names
    assert got.content == client.get("/flow/texts.zip").content  # the same store gives the same bytes


def test_the_miss_audit_shows_the_honest_statement_and_the_hits(repo, client):
    page = client.get("/missed?q=prices").text
    assert "does not mean a passage supports" in page and "prices" in page.split("Found by both")[1]
    assert "Neither method found anything" in client.get("/missed?q=zzzzqq").text


def test_the_table_screen_defines_columns_and_refuses_a_value_without_a_real_place(repo, client):
    assert client.post("/table/columns", data={"columns": "date:date\nplace:text"}, follow_redirects=False).status_code == 303
    bad = client.post("/table/cell", data={"item_id": repo.item, "column": "place", "value": "Tokat", "place": "x,y,0,3"})
    assert bad.status_code == 400
    ok = client.post("/table/cell", data={"item_id": repo.item, "column": "date", "value": "1649", "place": repo.place.rsplit(",", 2)[0] + ",56,60"},
                     follow_redirects=False)
    assert ok.status_code == 303 and "1649" in client.get("/table").text
    assert client.post("/table/cell", data={"item_id": repo.item, "column": "date", "value": "spring", "place": repo.place}).status_code == 400


def test_a_model_proposal_in_the_table_waits_for_approval_and_is_not_in_the_csv(repo, client):
    client.post("/table/columns", data={"columns": "place:text"})
    client.post("/table/cell", data={"item_id": repo.item, "column": "place", "value": "Tokat", "place": repo.place, "proposed_by_model": "true"})
    page = client.get("/table").text
    assert "model proposal" in page and "Approve this value" in page and "Tokat" not in client.get("/table.csv").text
    client.post("/table/approve", data={"cell_id": f"{repo.item}:place"})
    assert "Tokat" in client.get("/table.csv").text


def test_the_support_screen_reports_not_assessed_without_a_model_and_records_a_persons_decision(repo, client):
    shown = client.post("/support/check", data={"sentence": "Grain prices rose in Tokat.", "place": repo.place})
    assert shown.status_code == 200 and "Not assessed" in shown.text
    assert client.post("/support/decide", data={"sentence": "Grain prices rose in Tokat.", "place": repo.place, "supports": "yes"},
                       follow_redirects=False).status_code == 303
    again = client.post("/support/check", data={"sentence": "Grain prices rose in Tokat.", "place": repo.place})
    assert "Support confirmed by a person" in again.text


def test_a_place_that_does_not_exist_is_a_plain_error_on_the_support_screen(repo, client):
    page = client.post("/support/check", data={"sentence": "x y z w", "place": "a,b,0,3"})
    assert page.status_code == 400 and "does not resolve" in page.text


def test_a_classified_passage_is_refused_for_the_model_and_the_screen_says_so(repo, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://llm.example.test/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "k")
    repo.events.append("classification.set", target_id=repo.item, label="restricted", actor="ada")
    page = TestClient(build_app(repo)).post("/support/check", data={"sentence": "Grain prices rose in Tokat.", "place": repo.place,
                                                                      "use_model": "true"})
    assert page.status_code == 409 and "Nothing was sent" in page.text


def test_the_review_screen_shows_history_and_a_suggestion_apart_from_the_decision(repo, client):
    from dhra.discovery import review
    rec = Record.from_dict({"title": "On bridges", "authors": ["Kaya"], "year": 1999, "doi": "10.1234/abc"})
    save(repo, rec, actor="r")
    review.screen(repo, rec.record_id, "exclude", reason="off topic", actor="ada")
    review.screen(repo, rec.record_id, "uncertain", reason="abstract unclear", actor="grace")
    repo.events.append("review.suggested", record_id=rec.record_id, suggestion="include", reason="title fits", actor="model")
    page = client.get("/review").text
    assert "Earlier decisions" in page and "not a decision" in page and "Decided by" in page and "uncertain" in page
