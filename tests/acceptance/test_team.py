"""Project workspaces, entities, archives and report delivery. No network."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest
import requests
from fastapi.testclient import TestClient

from dhra.accounts import AccountStore
from dhra.delivery import DeliveryError, send_telegram
from dhra.entities import parse_proposals
from dhra.llm import LLMClient
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.limits import Limits
from dhra.rate_limit import RateLimiter
from dhra.web.team_routes import ZENODO
from dhra.zenodo import ZenodoAccessError, download_file
from dhra.zotero_import import ZoteroError, fetch_items, import_items

SITE = "https://testserver"


def app_at(tmp_path):
    return build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", session_secret="s" * 40,
                     limits=Limits(free_disk_mb=0))


def user(app, name):
    c = TestClient(app, base_url=SITE, follow_redirects=False)
    r = c.post("/signup", data={"username": name, "password": "password-123", "password_confirm": "password-123"})
    assert r.status_code == 303, r.text
    return c


def new_project(c, name="Tokat"):
    assert c.post("/projects", data={"name": name}).status_code == 303
    return re.findall(r"/projects/([0-9a-f]{16})/leave", c.get("/projects").text)[-1]


def switch(c, pid):
    return c.post("/projects/switch", data={"project_id": pid})


def found(c, word="ZEBRA"):
    return "Evidence (1)" in c.get(f"/evidence?q={word}").text


def test_a_project_is_shared_by_its_members_only(tmp_path):
    app = app_at(tmp_path)
    anna, ben, eve = (user(app, n) for n in ("anna", "ben", "eve"))
    pid = new_project(anna)
    switch(anna, pid)
    anna.post("/ingest", data={"source_id": "s", "text": "ZEBRA in the project"})
    assert switch(eve, pid).status_code == 404
    eve.cookies.set("dhra_project", pid)  # a forged cookie gives nothing
    assert not found(eve)
    anna.post(f"/projects/{pid}/members", data={"who": "ben", "role": "reader"})
    switch(ben, pid)
    assert found(ben)
    assert ben.post("/ingest", data={"source_id": "s", "text": "x"}).status_code == 403
    assert ben.post(f"/projects/{pid}/members", data={"who": "eve", "role": "owner"}).status_code == 403
    anna.post(f"/projects/{pid}/members", data={"who": "ben", "role": "remove"})
    assert not found(ben)
    switch(anna, "")
    anna.cookies.delete("dhra_project")
    assert not found(anna)  # the project's sources are not in her own corpus


def test_own_keys_are_not_shared_with_a_project(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_CONNECTIONS_KEY", "k" * 40)
    app = app_at(tmp_path)
    anna = user(app, "anna")
    switch(anna, new_project(anna))
    anna.post("/connections", data={"label": "mine", "kind": "anthropic", "api_key": "sk-test"})
    assert list((tmp_path / "accounts" / "users").rglob("connections.json"))
    assert not list((tmp_path / "accounts" / "projects").rglob("connections.json"))


def test_deleting_an_account_hands_the_project_on_or_removes_it(tmp_path):
    app = app_at(tmp_path)
    anna, ben = user(app, "anna"), user(app, "ben")
    shared, alone = new_project(anna, "alpha"), new_project(anna, "zulu")  # listed by name
    assert shared != alone
    anna.post(f"/projects/{shared}/members", data={"who": "ben", "role": "reader"})
    r = anna.post("/account/delete", data={"confirm_name": "anna", "password": "password-123"})
    assert r.status_code == 200, r.text
    data = json.loads((tmp_path / "accounts" / "projects.json").read_text())
    assert list(data) == [shared] and list(data[shared]["members"].values()) == ["owner"]
    assert not (tmp_path / "accounts" / "projects" / alone).exists()


def test_owner_erases_and_closes(tmp_path):
    app = app_at(tmp_path)
    anna = user(app, "anna")
    pid = new_project(anna)
    switch(anna, pid)
    item = anna.post("/ingest", data={"source_id": "s", "text": "ZEBRA"}).headers["location"].rsplit("/", 1)[1]
    assert anna.post(f"/projects/{pid}/erase", data={"item_id": item}).status_code == 303 and not found(anna)
    assert anna.post(f"/projects/{pid}/close", data={"confirm_name": "wrong"}).status_code == 400
    assert anna.post(f"/projects/{pid}/close", data={"confirm_name": "Tokat"}).status_code == 303
    assert not (tmp_path / "accounts" / "projects" / pid).exists()


def test_only_literal_quotations_are_proposed():
    reply = 'Here: [{"type":"place","quote":"Tokat","value":"Tokat"},{"type":"person","quote":"Invented","value":"x"},{"type":"date","quote":"1849","value":"soon"}]'
    got = parse_proposals(reply, "Tokat, 1849")
    assert [(e["type"], e["value"], e["start"]) for e in got] == [("place", "Tokat", 0), ("date", "", 7)]


def test_accepted_entities_appear_with_their_passage(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_GLM_BASE_URL", "https://model.example/v1")
    monkeypatch.setenv("DHRA_GLM_API_KEY", "k")
    reply = '[{"type":"place","quote":"Tokat","value":"Tokat"},{"type":"date","quote":"1849","value":"1849"}]'
    monkeypatch.setattr(LLMClient, "complete", lambda self, messages, **kw: reply)
    repo = DHRARepo(tmp_path)
    item, rep = repo.ingest_text("Tokat bridge, 1849", source_id="s")
    c = TestClient(build_app(repo), follow_redirects=False)
    url = c.post(f"/entities/propose/{item}").headers["location"]
    assert not repo.projection().assertions
    form = {"take": ["0", "1"], "value0": "Tokat", "point0": "40.31, 36.55", "value1": "1849", "actor": "a"}
    c.post(url, data=form)
    c.post(url, data=form)  # accepting twice adds nothing
    assert len(repo.projection().assertions) == 3
    page = c.get("/entities").text
    assert "1849" in page and f"/locator/{item}/{rep}/0/5" in page and "openstreetmap" in page
    assert c.get("/entities/places.geojson").json()["features"][0]["geometry"]["coordinates"] == [36.55, 40.31]


def test_zenodo_is_asked_only_after_approval(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr("dhra.web.team_routes.fetch_record_metadata",
                        lambda rid, **kw: calls.append(rid) or {"metadata": {"title": "ZEBRA data", "license": {"id": "cc-by-4.0"}},
                                               "files": [{"key": "a.txt", "size": 5, "links": {"self": "https://zenodo.org/a"}}]})
    repo = DHRARepo(tmp_path)
    c = TestClient(build_app(repo))
    assert "Acquire Zenodo record 123" in c.post("/archives/zenodo/preview", data={"record_id": "123"}).text and not calls
    c.post("/archives/zenodo/approve", data={"record_id": "123", "decision": "deny"})
    assert not calls
    assert c.post("/archives/zenodo/approve", data={"record_id": "123", "decision": "approve"}).status_code == 200
    assert calls == ["123"] and not repo.projection().pending_approvals
    assert next(iter(repo.projection().items.values())).acquisition.licence_id == "cc-by-4.0"


def test_zotero_records_are_read_once(tmp_path):
    repo = DHRARepo(tmp_path)
    items = [{"key": "A", "itemType": "book", "title": "Tokat", "creators": [{"lastName": "X"}]}, {"key": "B", "itemType": "note"}]
    assert import_items(repo, items, library="users/1") == (1, 0) and import_items(repo, items, library="users/1") == (0, 1)
    with pytest.raises(ZoteroError):
        fetch_items("users", "../1", "")
    assert TestClient(build_app(repo)).get("/export/zotero.json").json()[0]["title"] == "Tokat"


def test_telegram_errors_do_not_show_the_token():
    class Session:
        def post(self, url, **kw):
            raise requests.exceptions.ConnectionError(url)

    with pytest.raises(DeliveryError) as error:
        send_telegram("x", environ={"DHRA_TELEGRAM_BOT_TOKEN": "SECRET", "DHRA_TELEGRAM_CHAT_ID": "1"}, session=Session())
    assert "SECRET" not in str(error.value) and error.value.__cause__ is None


def test_pages_render(tmp_path):
    app = app_at(tmp_path)
    c = user(app, "anna")
    for path in ("/projects", "/entities", "/archives", "/events", "/account"):
        assert c.get(path).status_code == 200, path


def test_one_approved_zenodo_file_is_added(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr("dhra.web.team_routes.fetch_record_metadata", lambda rid, **kw: {
        "metadata": {}, "files": [{"key": "a.txt", "size": 5, "links": {"self": "https://zenodo.org/a"}}]})

    class Reply:
        content = b"ZEBRA"

        def raise_for_status(self):
            pass

    monkeypatch.setattr(requests.Session, "get", lambda self, url, **kw: asked.append((url, kw["headers"])) or Reply())
    repo = DHRARepo(tmp_path)
    c = TestClient(build_app(repo))
    form = {"record_id": "5", "filename": "a.txt", "decision": "approve", "token": "abc123"}
    assert c.post("/archives/zenodo/approve", data=form).status_code == 200
    assert asked[0][1]["Authorization"] == "Bearer abc123" and found(c)
    assert "abc123" not in repo.events.path.read_text()
    assert c.post("/archives/zenodo/approve", data={**form, "filename": "x.exe"}).status_code == 400


def test_the_zenodo_token_only_goes_to_zenodo_and_files_are_capped():
    source = ZENODO
    for entry in ({"links": {"self": "https://evil.example/f"}}, {"links": {"self": "https://zenodo.org/f"}, "size": 10**10}):
        with pytest.raises(ZenodoAccessError):
            download_file(entry, source=source, limiter=RateLimiter(), token="abc", session=SimpleNamespace())


def test_members_are_named_by_user_name_or_proven_address_only(tmp_path):
    app = app_at(tmp_path)
    anna = user(app, "anna")
    user(app, "ben")
    pid = new_project(anna)
    ben_id = AccountStore(tmp_path / "accounts").get_by_username("ben").user_id
    for who in (ben_id, "ben@unproven.example", "nobody"):
        assert anna.post(f"/projects/{pid}/members", data={"who": who, "role": "editor"}).status_code == 400, who
    assert anna.post(f"/projects/{pid}/members", data={"who": "Ben", "role": "editor"}).status_code == 303


def test_two_tabs_of_one_browser_work_in_two_projects_at_once(tmp_path):
    app = app_at(tmp_path)
    anna = user(app, "anna")
    one, two = new_project(anna, "One"), new_project(anna, "Two")
    assert anna.post(f"/p/{one}/ingest", data={"source_id": "s", "text": "ZEBRA in one"}).status_code == 303
    assert anna.post(f"/p/{two}/ingest", data={"source_id": "s", "text": "OKAPI in two"}).status_code == 303
    assert found(anna, "ZEBRA") is False and "dhra_project" not in anna.cookies  # no cookie was needed or set
    assert "Evidence (1)" in anna.get(f"/p/{one}/evidence?q=ZEBRA").text
    assert "Evidence (1)" not in anna.get(f"/p/{one}/evidence?q=OKAPI").text
    assert "Evidence (1)" in anna.get(f"/p/{two}/evidence?q=OKAPI").text
    assert "Evidence (1)" not in anna.get(f"/p/{two}/evidence?q=ZEBRA").text


def test_a_tab_keeps_its_prefix_on_links_forms_and_redirects(tmp_path):
    app = app_at(tmp_path)
    anna = user(app, "anna")
    pid = new_project(anna)
    page = anna.get(f"/p/{pid}/ingest").text
    assert f'action="/p/{pid}/ingest"' in page and f'href="/p/{pid}/evidence"' in page
    assert "/static/" in page and f"/p/{pid}/static/" not in page  # shared files stay shared
    done = anna.post(f"/p/{pid}/ingest", data={"source_id": "s", "text": "ZEBRA"})
    assert done.headers["location"].startswith(f"/p/{pid}/item/")


def test_the_address_only_names_a_project_and_membership_and_role_still_decide(tmp_path):
    app = app_at(tmp_path)
    anna, ben, eve = (user(app, n) for n in ("anna", "ben", "eve"))
    pid = new_project(anna)
    anna.post(f"/p/{pid}/ingest", data={"source_id": "s", "text": "ZEBRA secret"})
    assert "Evidence (1)" not in eve.get(f"/p/{pid}/evidence?q=ZEBRA").text  # not a member
    anna.post(f"/projects/{pid}/members", data={"who": "ben", "role": "reader"})
    assert "Evidence (1)" in ben.get(f"/p/{pid}/evidence?q=ZEBRA").text
    assert ben.post(f"/p/{pid}/ingest", data={"source_id": "s", "text": "x"}).status_code == 403  # a reader only reads
    forged = eve.get("/evidence?q=ZEBRA", headers={"x-dhra-project": pid}).text  # the header cannot be sent by hand
    assert "Evidence (1)" not in forged


def test_the_projects_page_offers_a_tab_of_its_own(tmp_path):
    app = app_at(tmp_path)
    anna = user(app, "anna")
    pid = new_project(anna)
    assert f'href="/p/{pid}/"' in anna.get("/projects").text


def test_the_project_list_and_switch_inside_a_tab_leave_the_tabs_project(tmp_path):
    app = app_at(tmp_path)
    anna = user(app, "anna")
    pid = new_project(anna)
    page = anna.get(f"/p/{pid}/ingest").text
    assert 'action="/projects/switch"' in page and f'action="/p/{pid}/projects/switch"' not in page  # "back to my own corpus" really leaves
    assert f'href="/p/{pid}/evidence"' in page
