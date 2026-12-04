"""Institutional models for academic accounts only; personal keys under a separate server key."""

import pytest
from fastapi.testclient import TestClient

from dhra.accounts import AccountStore
from dhra.connections import ConnectionStore, master_key
from dhra.ocr import OCRError
from dhra.institution import institutional
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.model_access import may_use
from dhra.web.security import SecurityConfig

MASTER = "m" * 40
UNI = "https://gpustack.unibe.ch/v1"


def test_university_hosts_count_even_undeclared():
    assert institutional(UNI, "", {}) and institutional("http://x", "institutional", {})
    assert not institutional("https://evil-unibe.ch.example.com/v1", "", {})
    assert not institutional("https://notunibe.ch/v1", "external", {})


def test_only_academic_accounts_use_institutional_models(tmp_path):
    store = AccountStore(tmp_path)
    account = store.create_account("guest", "a long passphrase 1")
    assert not may_use("u", None, {}, {}, base_url=UNI)
    assert not may_use("u", account, {}, {}, base_url=UNI)
    assert may_use("u", None, {}, {}, base_url=UNI, single_user=True)
    store.set_academic(account.user_id, True)
    assert may_use("u", AccountStore(tmp_path).get_by_id(account.user_id), {}, {}, base_url=UNI)
    assert may_use("x", None, {}, {}, base_url="https://api.example.com/v1")


def test_master_key_must_be_long_and_outside_the_data(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    assert master_key(data, {}) is None
    with pytest.raises(ValueError):
        master_key(data, {"DHRA_CONNECTIONS_KEY": "short"})
    (data / "k").write_text(MASTER)
    with pytest.raises(ValueError, match="outside"):
        master_key(data, {"DHRA_CONNECTIONS_KEY_FILE": str(data / "k")})
    (tmp_path / "k").write_text(MASTER + "\n")
    assert master_key(data, {"DHRA_CONNECTIONS_KEY_FILE": str(tmp_path / "k")}) == MASTER


def test_keys_from_the_session_secret_move_to_the_master_key(tmp_path):
    old = ConnectionStore(tmp_path, "session-secret")
    cid = old.add(label="mine", kind="gemini", api_key="abc123")
    new = ConnectionStore(tmp_path, MASTER, ("session-secret",))
    client = new.llm_client(cid, f"own:{cid}")
    assert client.config.api_key == "abc123" and "abc123" not in repr(client.config)
    assert ConnectionStore(tmp_path, MASTER).llm_client(cid, "own:x").config.api_key == "abc123"
    assert "abc123" not in (tmp_path / "connections.json").read_text()


def test_connection_key_rotation_rewraps_every_key(tmp_path):
    old = ConnectionStore(tmp_path, "o" * 40)
    one = old.add(label="one", kind="gemini", api_key="first")
    old.add(label="two", kind="anthropic", api_key="second")
    current = ConnectionStore(tmp_path, "n" * 40, ("o" * 40,))
    assert current.rotate_all() == 2
    assert current.rotate_all() == 0
    assert ConnectionStore(tmp_path, "n" * 40).llm_client(one, "own:one").config.api_key == "first"
    with pytest.raises(OCRError, match="can no longer be decrypted"):
        old.llm_client(one, "own:one")


def test_byok_policy_applies_to_saved_keys_too(tmp_path, monkeypatch):
    store = ConnectionStore(tmp_path, MASTER)
    cid = store.add(label="mine", kind="gemini", api_key="abc123")
    monkeypatch.setenv("DHRA_BYOK_POLICY", "disabled")
    with pytest.raises(OCRError, match="disabled"):
        store.llm_client(cid, "own:x")
    with pytest.raises(OCRError, match="disabled"):
        store.add(label="other", kind="gemini", api_key="abc123")
    monkeypatch.setenv("DHRA_BYOK_POLICY", "allow")
    monkeypatch.setenv("DHRA_BYOK_ALLOWED_HOSTS", "api.example.org")
    with pytest.raises(OCRError, match="not allowed"):
        store.llm_client(cid, "own:x")


def test_operator_rotation_covers_account_stores(tmp_path, monkeypatch):
    from scripts.rotate_connections import rotate

    accounts = AccountStore(tmp_path / "accounts")
    account = accounts.create_account("anna", "password-123")
    root = accounts.user_store_path(account.user_id)
    root.mkdir(parents=True, exist_ok=True)
    cid = ConnectionStore(root, "o" * 40).add(label="mine", kind="gemini", api_key="private")
    monkeypatch.setenv("DHRA_CONNECTIONS_KEY", "n" * 40)
    monkeypatch.setenv("DHRA_CONNECTIONS_KEY_PREVIOUS", "o" * 40)
    assert rotate(tmp_path / "accounts") == (1, 1)
    assert ConnectionStore(root, "n" * 40).llm_client(cid, "own:x").config.api_key == "private"


def _site(tmp_path, monkeypatch, key):
    monkeypatch.setenv("DHRA_LLM_MODELS", '[{"id":"uni","base_url":"%s","model":"q","api_key":"k"}]' % UNI)
    if key:
        monkeypatch.setenv("DHRA_CONNECTIONS_KEY", MASTER)
    app = build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a", session_secret="s" * 40,
                    security=SecurityConfig(require_auth=False))
    client = TestClient(app, base_url="https://testserver")
    assert client.post("/signup", data={"username": "guest", "password": "a long passphrase 1", "password_confirm": "a long passphrase 1"},
                       follow_redirects=False).status_code == 303
    return client


def test_web_hides_the_university_model_and_refuses_keys_without_master(tmp_path, monkeypatch):
    client = _site(tmp_path, monkeypatch, key=False)
    assert 'value="uni"' not in client.get("/chat").text
    assert client.post("/connections", data={"label": "x", "kind": "gemini", "api_key": "abc"}).status_code == 403


def test_web_offers_own_key_for_chat_and_the_university_model_after_admission(tmp_path, monkeypatch):
    client = _site(tmp_path, monkeypatch, key=True)
    assert client.post("/connections", data={"label": "mine", "kind": "gemini", "api_key": "abc"},
                       follow_redirects=False).status_code == 303
    page = client.get("/chat").text
    assert "own key" in page and 'value="uni"' not in page
    store = AccountStore(tmp_path / "a")
    store.set_academic(store.get_by_username("guest").user_id, True)
    assert 'value="uni"' in client.get("/chat").text


def test_gateway_is_absent_for_the_public(monkeypatch):
    from dhra.interpreter import gpustack
    from dhra.interpreter.config import settings

    monkeypatch.setattr(settings, "gpustack_base_url", UNI)
    monkeypatch.setattr(settings, "gpustack_api_key", "k")
    token = gpustack.permitted.set(False)
    try:
        assert not gpustack.configured()
    finally:
        gpustack.permitted.reset(token)
    assert gpustack.configured()


@pytest.mark.parametrize("security, opt_in, open_", [
    (SecurityConfig(), False, False),  # no accounts, answers anybody
    (SecurityConfig().local_only(), False, True),
    (SecurityConfig(trust_proxy=True).local_only(), False, False),
    (SecurityConfig(allowed_origins=frozenset({"https://x.example.org"})).local_only(), False, False),
    (SecurityConfig(), True, True),
])
def test_no_accounts_is_not_proof_of_one_person(tmp_path, monkeypatch, security, opt_in, open_):
    monkeypatch.setenv("DHRA_LLM_MODELS", '[{"id":"uni","label":"UNI-MODEL","base_url":"%s","model":"q","api_key":"k"},'
                       '{"id":"two","label":"OTHER","base_url":"https://api.example.com/v1","model":"q","api_key":"k"},'
                       '{"id":"three","label":"THIRD","base_url":"https://api.example.com/v1","model":"q","api_key":"k"}]' % UNI)
    if opt_in:
        monkeypatch.setenv("DHRA_SINGLE_USER", "1")
    page = TestClient(build_app(DHRARepo(tmp_path), security=security), base_url="http://127.0.0.1").get("/chat").text
    assert ("UNI-MODEL" in page) is open_
