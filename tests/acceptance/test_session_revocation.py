"""Sign out everywhere, operator unlink, and the cached account registry."""

import time

from dhra.accounts import AccountStore
from tests.acceptance.test_access_hardening import _member, _site
from tests.acceptance.test_sign_in_and_erasure import browser, external


def test_sign_out_everywhere_ends_other_sessions(tmp_path):
    app, _, idp = _site(tmp_path)
    _member(idp)
    first, _, _ = external(app, idp, "switch")
    second, _, _ = external(app, idp, "switch")
    assert second.get("/account").status_code == 200
    assert first.post("/account/sign-out-everywhere").status_code == 303
    assert second.get("/account").status_code != 200


def test_changes_by_another_process_are_seen_at_once(tmp_path):
    app, _, idp = _site(tmp_path)
    _member(idp)
    client, _, _ = external(app, idp, "switch")
    assert client.get("/account").status_code == 200
    operator = AccountStore(tmp_path / "acc")
    uid = operator.accounts()[0].user_id
    operator.operator_unlink(uid, "switch")
    assert client.get("/account").status_code != 200
    assert not operator.get_by_id(uid).identities


def test_registry_is_not_reread_while_unchanged(tmp_path, monkeypatch):
    store = AccountStore(tmp_path)
    store.create_account("ada", "password-123")
    store.accounts()
    monkeypatch.setattr(store.events, "read_all", lambda: (_ for _ in ()).throw(AssertionError("reread")))
    assert store.get_by_username("ada")


def test_switch_linked_session_requires_fresh_affiliation_check(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_MEMBER_SESSION_MAX_AGE", "1")
    app, _, idp = _site(tmp_path)
    _member(idp)
    client, _, _ = external(app, idp, "switch")
    assert client.get("/account").status_code == 200
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now + 2)
    assert client.get("/account").status_code != 200
