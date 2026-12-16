"""Role choice (student, researcher, educator) and the role-based home page. No page is closed to any role."""

import re

import pytest
from fastapi.testclient import TestClient

from dhra.accounts import AccountsError, AccountStore
from dhra.repo import DHRARepo
from dhra.roles import PATHS, ROLES, normalize
from dhra.web.app import build_app
from dhra.web.limits import Limits

SITE = "https://testserver"
NAV_ALL = ("/evidence", "/chat", "/claims", "/claim-graph", "/discovery", "/review", "/support", "/table", "/flow", "/audio",
           "/interpreter", "/teaching", "/presentation", "/events", "/standards", "/sources", "/ingest", "/trace")


@pytest.fixture
def repo(tmp_path):
    return DHRARepo(tmp_path / "s")


@pytest.fixture
def client(repo):
    return TestClient(build_app(repo))


def test_only_the_three_roles_are_accepted_and_anything_else_is_nothing():
    assert ROLES == ("student", "researcher", "educator")
    assert [normalize(r) for r in ("student", " Educator ", "RESEARCHER")] == ["student", "educator", "researcher"]
    for bad in ("", None, "admin", "student; drop", "<script>", "x" * 500):
        assert normalize(bad) == ""


def test_every_step_shown_points_to_a_page_that_exists(repo, client):
    for role in ROLES:
        assert len(PATHS[role]) >= 4
        block = client.get(f"/?role={role}").text.split('class="role-path"')[1].split("</ol>")[0]
        links = re.findall(r'href="(/[^"]*)"', block)
        assert len(links) >= 4
        for url in links:
            assert client.get(url, follow_redirects=True).status_code == 200, (role, url)


def test_the_project_step_is_shown_only_where_projects_exist(tmp_path):
    plain = TestClient(build_app(DHRARepo(tmp_path / "a"))).get("/?role=educator").text
    assert 'href="/projects"' not in plain.split('class="role-path"')[1].split("</ol>")[0]
    app = build_app(DHRARepo(tmp_path / "b"), accounts_dir=tmp_path / "acc", session_secret="s" * 40, limits=Limits(free_disk_mb=0))
    c = TestClient(app, base_url=SITE, follow_redirects=False)
    c.post("/signup", data={"username": "ada", "password": "password-123", "password_confirm": "password-123"})
    assert 'href="/projects"' in c.get("/?role=educator").text.split('class="role-path"')[1].split("</ol>")[0]


def test_without_a_role_the_home_page_offers_the_three_roles(client):
    page = client.get("/").text
    for role in ROLES:
        assert f"/?role={role}" in page
    assert "Your path" not in page


def test_choosing_a_role_shows_its_path_and_is_remembered_in_a_cookie(client):
    page = client.get("/?role=educator")
    assert page.status_code == 200 and "Your path" in page.text and "dhra_role=educator" in page.headers["set-cookie"]
    for url in ("/teaching", "/presentation", "/ingest", "/support", "/claims"):
        assert f'href="{url}"' in page.text.split('class="role-path"')[1].split("</ol>")[0]
    again = client.get("/").text  # the cookie is sent back
    assert "Your path" in again and 'href="/presentation"' in again


def test_the_paths_differ_by_role(client):
    first = {role: tuple(u for u, _ in PATHS[role]) for role in ROLES}
    assert len(set(first.values())) == 3
    assert first["student"][0] != first["researcher"][0]


@pytest.mark.parametrize("bad", ["admin", "", "<script>alert(1)</script>", "student%0d%0aSet-Cookie:x=y"])
def test_an_unknown_role_is_ignored_and_sets_no_cookie(client, bad):
    page = client.get(f"/?role={bad}")
    assert page.status_code == 200 and "dhra_role" not in page.headers.get("set-cookie", "") and "<script>alert(1)" not in page.text


@pytest.mark.parametrize("role", ROLES)
def test_no_page_is_closed_to_any_role(client, role):
    page = client.get(f"/?role={role}").text
    for url in NAV_ALL:
        assert f'href="{url}"' in page, (role, url)


def test_the_role_can_be_changed_and_the_page_says_how(client):
    client.get("/?role=student")
    page = client.get("/?role=researcher").text
    assert 'href="/discovery"' in page and "Change role" in page


@pytest.mark.parametrize("lang", ["en", "de", "fr", "it"])
def test_the_role_blocks_are_translated(client, lang):
    client.cookies.set("dhra_lang", lang)
    for url in ("/", "/?role=student", "/?role=researcher", "/?role=educator"):
        assert not re.findall(r"(?<![/\w.])roles\.[a-z_]+\b", client.get(url).text), (lang, url)


def _signed_in(tmp_path):
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", session_secret="s" * 40, limits=Limits(free_disk_mb=0))
    a = TestClient(app, base_url=SITE, follow_redirects=False)
    assert a.post("/signup", data={"username": "ada", "password": "password-123", "password_confirm": "password-123"}).status_code == 303
    return app, a


def test_a_signed_in_account_keeps_its_role_across_devices(tmp_path):
    app, a = _signed_in(tmp_path)
    assert a.post("/role", data={"role": "educator"}).status_code == 303
    other_device = TestClient(app, base_url=SITE, follow_redirects=False)
    other_device.post("/login", data={"username": "ada", "password": "password-123"})
    page = other_device.get("/").text
    assert "Your path" in page and 'href="/presentation"' in page
    assert AccountStore(tmp_path / "accounts").get_by_username("ada").role == "educator"


def test_a_get_link_never_writes_to_an_account(tmp_path):
    app, a = _signed_in(tmp_path)
    assert "Your path" in a.get("/?role=student").text  # this browser shows it, through the cookie
    assert AccountStore(tmp_path / "accounts").get_by_username("ada").role == ""  # but nothing was stored
    assert "dhra_role" not in a.cookies  # and no cookie is left behind that could disagree with the account later


def test_changing_the_role_from_another_site_is_refused(tmp_path):
    app, a = _signed_in(tmp_path)
    for headers in ({"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}):
        assert a.post("/role", data={"role": "student"}, headers=headers).status_code in (400, 403)
    assert AccountStore(tmp_path / "accounts").get_by_username("ada").role == ""


def test_the_role_form_refuses_an_unknown_role(tmp_path):
    app, a = _signed_in(tmp_path)
    assert a.post("/role", data={"role": "admin"}).status_code == 400
    assert AccountStore(tmp_path / "accounts").get_by_username("ada").role == ""


def test_erasing_the_account_takes_the_role_with_it_and_a_made_up_role_is_refused(tmp_path):
    store = AccountStore(tmp_path / "accounts")
    account = store.create_account("ada", "password-123")
    store.set_role(account.user_id, "student")
    assert store.get_by_id(account.user_id).role == "student"
    with pytest.raises(AccountsError):
        store.set_role(account.user_id, "admin")
    assert store.get_by_id(account.user_id).role == "student"
    store.erase(account.user_id)
    assert store.get_by_id(account.user_id) is None
    assert "role" not in (tmp_path / "accounts" / "accounts.jsonl").read_text()


def test_a_signed_in_person_chooses_through_a_form_and_a_guest_through_a_link(tmp_path):
    app, a = _signed_in(tmp_path)
    page = a.get("/").text
    assert 'action="/role"' in page and "/?role=student" not in page
    guest = TestClient(build_app(DHRARepo(tmp_path / "g"))).get("/").text
    assert "/?role=student" in guest and 'action="/role"' not in guest
