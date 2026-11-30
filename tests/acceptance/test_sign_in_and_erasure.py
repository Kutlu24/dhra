"""E-mail sign-up, external sign-in and deleting one's own data. No network:
the mail server and the identity provider are stand-ins; the provider signs
real RS256/ES256 tokens so the verification is exercised."""

from __future__ import annotations

import html
import json
import re
import threading
import time
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from fastapi.testclient import TestClient

from dhra.accounts import AccountsError, AccountStore, normalise_email
from dhra.annotation import add_annotation
from dhra.drafting import create_draft
from dhra.erasure import erase_drafts, erase_item
from dhra.models import Locator
from dhra.repo import DHRARepo
from dhra.web.app import build_app
from dhra.web.oidc import OIDCClient, Provider, providers_from_env

SITE = "https://testserver"
SECRET = "test-secret-test-secret-test-secret"


class FakeMailer:
    def __init__(self):
        self.sent = []

    def send(self, to, subject, body):
        self.sent.append((to, subject, body))

    def link(self):
        return re.search(r"https://testserver(/\S+)", self.sent[-1][2]).group(1)


class FakeProvider:
    """Discovery, token and key endpoints of one identity provider."""

    def __init__(self, issuer="https://id.example"):
        self.issuer = issuer
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.claims = {"sub": "p-1", "email": "Eva@Unibe.ch", "email_verified": True}
        self.override: dict = {}
        self.userinfo: dict | None = None
        self.nonce = None
        self.token_requests = []
        self.sign_with = None

    def request(self, method, url, **kw):
        if url.endswith("/.well-known/openid-configuration"):
            return _Json({"issuer": self.issuer, "authorization_endpoint": self.issuer + "/auth",
                          "token_endpoint": self.issuer + "/token", "jwks_uri": self.issuer + "/keys",
                          "userinfo_endpoint": self.issuer + "/userinfo" if self.userinfo is not None else None,
                          "token_endpoint_auth_methods_supported": ["client_secret_post"]})
        if url.endswith("/keys"):
            jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
            return _Json({"keys": [{**jwk, "kid": "k1", "use": "sig"}]})
        if url.endswith("/userinfo"):
            return _Json(self.userinfo)
        assert method == "POST" and url.endswith("/token")
        self.token_requests.append(kw["data"])
        now = int(time.time())
        claims = {"iss": self.issuer, "aud": "client-1", "iat": now, "exp": now + 300, "nonce": self.nonce, **self.claims, **self.override}
        token = jwt.encode(claims, self.sign_with or self.key, algorithm="RS256", headers={"kid": "k1"})
        return _Json({"id_token": token, "access_token": "at"})


class _Json:
    status_code = 200

    def __init__(self, data):
        self.data = data

    def json(self):
        return self.data


def make_app(tmp_path, *, mail=True, provider_ids=("google",), **kw):
    idp = FakeProvider()
    providers = {p: Provider(p, p.title(), idp.issuer, "client-1", "s3cret") for p in provider_ids}
    mailer = FakeMailer() if mail else None
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", session_secret=SECRET,
                    public_url=SITE, mailer=mailer, sign_in_providers=providers, oidc_client=OIDCClient(idp), **kw)
    return app, mailer, idp


def browser(app):
    return TestClient(app, base_url=SITE, follow_redirects=False)


def sign_up(app, mailer, email="anna@example.org", password="password-123"):
    c = browser(app)
    assert c.post("/signup/email", data={"email": email}).status_code == 200
    path = mailer.link()
    token = parse_qs(urlsplit(path).query)["token"][0]
    assert c.get(path).status_code == 200
    r = c.post("/signup/confirm", data={"token": token, "password": password, "password_confirm": password})
    assert r.status_code == 303, r.text
    return c


def external(app, idp, provider="google", client=None):
    c = client or browser(app)
    start = c.get(f"/auth/{provider}/start")
    assert start.status_code == 303, start.text
    q = parse_qs(urlsplit(start.headers["location"]).query)
    idp.nonce = q["nonce"][0]
    return c, c.get(f"/auth/{provider}/callback", params={"code": "c", "state": q["state"][0]}), q


def connect(client, idp, provider="google", password="password-123"):
    """Asks to connect a provider; returns what the provider would send back."""
    r = client.post(f"/account/connect/{provider}", data={"password": password})
    assert r.status_code == 200, r.text
    url = html.unescape(re.search(r'class="provider-button" href="([^"]+)"', r.text).group(1))
    q = parse_qs(urlsplit(url).query)
    idp.nonce = q["nonce"][0]
    return {"code": "c", "state": q["state"][0]}, r


# --- e-mail ----------------------------------------------------------------


def test_email_signup_creates_the_account_only_after_the_link(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    c = browser(app)
    c.post("/signup/email", data={"email": " Anna@Example.org "})
    assert AccountStore(tmp_path / "accounts").get_by_email("anna@example.org") is None
    assert mailer.sent[0][0] == "anna@example.org" and "/signup/confirm?token=" in mailer.sent[0][2]
    signed_in = sign_up(app, mailer)
    assert signed_in.get("/account").status_code == 200
    token = parse_qs(urlsplit(mailer.link()).query)["token"][0]
    again = browser(app).post("/signup/confirm", data={"token": token, "password": "other-password", "password_confirm": "other-password"})
    assert again.status_code == 400  # a used link
    fresh = browser(app)
    assert fresh.post("/login", data={"username": "ANNA@example.org", "password": "password-123"}).status_code == 303


def test_signup_answer_does_not_reveal_existing_accounts(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    sign_up(app, mailer)
    known = browser(app).post("/signup/email", data={"email": "anna@example.org"})
    unknown = browser(app).post("/signup/email", data={"email": "nobody@example.org"})
    assert known.status_code == unknown.status_code == 200
    strip = lambda r: re.sub(r"dhra\.css\?v=\w+", "", r.text)
    assert strip(known) == strip(unknown)
    assert "/password/reset?" in mailer.sent[-2][2] and "/signup/confirm?" in mailer.sent[-1][2]


def test_mail_requests_are_limited_per_address(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    for _ in range(6):
        assert browser(app).post("/signup/email", data={"email": "x@example.org"}).status_code == 200
    assert len(mailer.sent) == 3


def test_reset_link_works_once_and_ends_older_sessions(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    old_session = sign_up(app, mailer)
    time.sleep(1.1)  # session times have a resolution of one second
    c = browser(app)
    c.post("/password/forgot", data={"email": "anna@example.org"})
    path = mailer.link()
    token = parse_qs(urlsplit(path).query)["token"][0]
    form = {"token": token, "password": "brand-new-password", "password_confirm": "brand-new-password"}
    assert c.post("/password/reset", data=form).status_code == 303
    assert c.post("/password/reset", data=form).status_code == 400
    assert old_session.get("/account").status_code == 303  # signed out
    assert c.get("/account").status_code == 200
    assert browser(app).post("/login", data={"username": "anna@example.org", "password": "password-123"}).status_code == 200


def test_links_use_the_configured_address_not_the_request_host(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    browser(app).post("/signup/email", data={"email": "a@example.org"}, headers={"Host": "evil.example"})
    assert "evil.example" not in mailer.sent[-1][2] and "https://testserver/signup/confirm" in mailer.sent[-1][2]


def test_free_user_names_are_off_once_proof_of_identity_exists(tmp_path):
    app, _, _ = make_app(tmp_path)
    r = browser(app).post("/signup", data={"username": "x", "password": "password-123", "password_confirm": "password-123"})
    assert r.status_code == 403
    page = browser(app).get("/signup").text
    assert "/auth/google/start" in page and 'action="/signup/email"' in page and 'action="/signup"' not in page


def test_user_names_cannot_look_like_addresses(tmp_path):
    app = build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a")
    r = browser(app).post("/signup", data={"username": "victim@unibe.ch", "password": "password-123", "password_confirm": "password-123"})
    assert AccountStore(tmp_path / "a").get_by_username("victim@unibe.ch") is None and r.status_code == 200


def test_email_validation():
    assert normalise_email(" A.B+c@Students.Unibe.CH ") == "a.b+c@students.unibe.ch"
    for bad in ("a@b", "a b@c.ch", "a@b.ch\nBcc: x@y.ch", "<a@b.ch>", "a@b.ch,c@d.ch", "x" * 250 + "@b.ch"):
        assert normalise_email(bad) is None, bad


def test_simultaneous_signups_with_one_name_give_one_account(tmp_path):
    store, won = AccountStore(tmp_path), []

    def go():
        try:
            store.create_account("same", "password-123")
            won.append(1)
        except AccountsError:
            pass

    threads = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(won) == 1


def test_configuration_errors_are_loud(tmp_path):
    with pytest.raises(ValueError):
        providers_from_env({"DHRA_GOOGLE_CLIENT_ID": "only-the-id"})
    with pytest.raises(ValueError):
        build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a", session_secret=SECRET, mailer=FakeMailer(), sign_in_providers={})
    with pytest.raises(ValueError):
        build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a", session_secret=SECRET, mailer=FakeMailer(),
                  sign_in_providers={}, public_url="http://dhra.example.org")


# --- external providers ----------------------------------------------------


def test_external_signin_creates_one_account_and_reuses_it(tmp_path):
    app, _, idp = make_app(tmp_path)
    c, r, q = external(app, idp)
    assert r.status_code == 303 and c.get("/account").status_code == 200
    assert q["redirect_uri"] == ["https://testserver/auth/google/callback"] and q["code_challenge_method"] == ["S256"]
    assert idp.token_requests[-1]["code_verifier"]
    external(app, idp)
    accounts = list(AccountStore(tmp_path / "accounts")._fold()[0].values())
    assert len(accounts) == 1 and accounts[0].email == "eva@unibe.ch" and not accounts[0].password_hash


def test_unverified_address_is_not_kept(tmp_path):
    app, _, idp = make_app(tmp_path)
    idp.claims = {"sub": "p-2", "email": "victim@unibe.ch", "email_verified": False}
    external(app, idp)
    store = AccountStore(tmp_path / "accounts")
    assert store.get_by_identity("google", "p-2").email is None and store.get_by_email("victim@unibe.ch") is None


def test_address_from_userinfo_is_used(tmp_path):
    app, _, idp = make_app(tmp_path, provider_ids=("switch",))
    idp.claims = {"sub": "p-3"}
    idp.userinfo = {"sub": "p-3", "email": "s@unibe.ch", "email_verified": True}
    external(app, idp, "switch")
    assert AccountStore(tmp_path / "accounts").get_by_identity("switch", "p-3").email == "s@unibe.ch"
    idp.claims, idp.userinfo = {"sub": "p-4"}, {"sub": "someone-else", "email": "t@unibe.ch", "email_verified": True}
    assert external(app, idp, "switch")[1].status_code == 400


def test_existing_address_is_never_joined_silently_but_can_be_connected(tmp_path):
    app, mailer, idp = make_app(tmp_path)
    mine = sign_up(app, mailer, "eva@unibe.ch")
    stranger, r, _ = external(app, idp)
    assert r.status_code == 409 and stranger.get("/account").status_code == 303
    answer, _ = connect(mine, idp)
    linked = mine.get("/auth/google/callback", params=answer)
    assert linked.status_code == 303 and linked.headers["location"] == "/account?done=connected"
    assert "dhra_session=" not in linked.headers.get("set-cookie", "")  # connecting is not signing in
    to, _subject, body = mailer.sent[-1]
    assert to == "eva@unibe.ch" and "Google" in body
    again, r, _ = external(app, idp)
    assert r.status_code == 303 and "eva@unibe.ch" in again.get("/account").text


@pytest.mark.parametrize("bad", [
    {"aud": "another-app"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "replayed"}, {"aud": ["client-1", "other"]},
])
def test_wrong_tokens_are_refused(tmp_path, bad):
    app, _, idp = make_app(tmp_path)
    idp.override = bad
    c, r, _ = external(app, idp)
    assert r.status_code == 400 and c.get("/account").status_code == 303


def test_token_signed_by_someone_else_is_refused(tmp_path):
    app, _, idp = make_app(tmp_path)
    idp.sign_with = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    assert external(app, idp)[1].status_code == 400


def test_callback_needs_the_cookie_and_state_of_this_browser(tmp_path):
    app, _, idp = make_app(tmp_path)
    c = browser(app)
    q = parse_qs(urlsplit(c.get("/auth/google/start").headers["location"]).query)
    idp.nonce = q["nonce"][0]
    assert browser(app).get("/auth/google/callback", params={"code": "c", "state": q["state"][0]}).status_code == 400
    assert c.get("/auth/google/callback", params={"code": "c", "state": "forged"}).status_code == 400
    assert idp.token_requests == []
    # one attempt per started sign-in
    assert c.get("/auth/google/callback", params={"code": "c", "state": q["state"][0]}).status_code == 400


def test_closed_signup_admits_only_existing_accounts(tmp_path, monkeypatch):
    app, _, idp = make_app(tmp_path)
    external(app, idp)
    monkeypatch.setenv("DHRA_SIGNUP", "closed")
    closed, _, idp2 = make_app(tmp_path)
    assert external(closed, idp2)[1].status_code == 303
    idp2.claims = {"sub": "new-person"}
    assert external(closed, idp2)[1].status_code == 403
    assert browser(closed).post("/signup/email", data={"email": "n@example.org"}).status_code == 403


def test_apple_form_post_is_accepted_only_from_apple(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_REQUIRE_AUTH", "1")
    app, _, idp = make_app(tmp_path, provider_ids=("apple",))
    c = browser(app)
    start = c.get("/auth/apple/start")
    q = parse_qs(urlsplit(start.headers["location"]).query)
    assert q["response_mode"] == ["form_post"]
    cookie = start.headers["set-cookie"].lower()
    assert "samesite=none" in cookie and "secure" in cookie and "httponly" in cookie
    idp.nonce = q["nonce"][0]
    form = {"code": "c", "state": q["state"][0]}
    assert c.post("/auth/apple/callback", data=form, headers={"Origin": "https://evil.example"}).status_code == 403
    assert c.post("/signup/email", data={"email": "a@b.ch"}, headers={"Origin": "https://appleid.apple.com"}).status_code == 403
    forwarded = c.post("/auth/apple/callback", data=form, headers={"Origin": "https://appleid.apple.com"})
    assert forwarded.status_code == 303 and forwarded.headers["location"].startswith("/auth/apple/callback?code=")
    assert c.get(forwarded.headers["location"]).status_code == 303
    assert c.get("/account").status_code == 200


def test_apple_client_secret_is_a_signed_token():
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    provider = Provider("apple", "Apple", "https://appleid.apple.com", "ch.example.dhra", apple_team_id="TEAM", apple_key_id="KEY", apple_private_key=pem)
    secret = OIDCClient()._client_secret(provider)
    claims = jwt.decode(secret, key.public_key(), algorithms=["ES256"], audience="https://appleid.apple.com")
    assert (claims["iss"], claims["sub"]) == ("TEAM", "ch.example.dhra") and jwt.get_unverified_header(secret)["kid"] == "KEY"


# --- deleting data ----------------------------------------------------------

MARK = "Zebrafinch-ledger-1849"


def _everything(root):
    return b"".join(p.read_bytes() for p in root.rglob("*") if p.is_file())


def test_erasing_a_source_removes_every_trace_and_nothing_else(tmp_path):
    repo = DHRARepo(tmp_path / "s")
    gone, rep = repo.ingest_text(f"{MARK} was found in the bridge register.", source_id="private-source")
    kept, kept_rep = repo.ingest_text("The market burned in 1867.", source_id="other")
    loc = Locator(item_id=gone, rep_id=rep, start=0, end=len(MARK))
    repo.assess_claim(claim_id="c1", claim_text=f"About {MARK}", supporting=[loc])
    repo.assess_claim(claim_id="c10", claim_text="Fire in the market", supporting=[Locator(item_id=kept, rep_id=kept_rep, start=0, end=10)])
    add_annotation(repo, target_type="claim", target_id="c1", text=f"note on {MARK}", actor="r")
    add_annotation(repo, target_type="item", target_id=gone, text=f"{MARK} again", actor="r")
    add_annotation(repo, target_type="claim", target_id="c10", text="keep this note", actor="r")
    create_draft(repo, kind="k", text=f"Draft quoting {MARK} from {gone}", actor="r")
    create_draft(repo, kind="k", text="unrelated draft", actor="r")
    before = repo.events.max_seq()

    assert erase_item(repo, item_id=gone, actor="r")

    assert MARK.encode() not in _everything(repo.root) and b"private-source" not in _everything(repo.root)
    projection = repo.projection()
    assert set(projection.items) == {kept} and set(projection.claims) == {"c10"}
    assert b"keep this note" in _everything(repo.root) and b"unrelated draft" in _everything(repo.root)
    assert repo.events.max_seq() > before  # sequence numbers are not reused
    repo.ingest_text("later", source_id="l")
    seqs = [e["seq"] for e in repo.events.read_all()]
    assert seqs == sorted(set(seqs))
    assert not erase_item(repo, item_id=gone, actor="r")
    assert erase_drafts(repo, actor="r") == 1 and b"unrelated draft" not in _everything(repo.root)


def test_a_file_shared_by_two_sources_survives_until_both_are_gone(tmp_path):
    repo = DHRARepo(tmp_path / "s")
    a, _ = repo.ingest_text("identical bytes", source_id="a")
    b, _ = repo.ingest_text("identical bytes", source_id="b")
    erase_item(repo, item_id=a, actor="r")
    assert repo.blobs.get(repo.projection().items[b].blob_sha256) == b"identical bytes"
    erase_item(repo, item_id=b, actor="r")
    assert not [p for p in (repo.root / "blobs").rglob("*") if p.is_file()]


def test_a_person_can_only_delete_their_own_source(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    anna, ben = sign_up(app, mailer, "anna@example.org"), sign_up(app, mailer, "ben@example.org")
    item = anna.post("/ingest", data={"source_id": "mine", "text": MARK}).headers["location"].rsplit("/", 1)[1]
    assert ben.post(f"/account/sources/{item}/delete", data={"confirm": "yes"}).status_code == 404
    assert anna.post(f"/account/sources/{item}/delete").status_code == 400  # not confirmed
    assert anna.post(f"/account/sources/{item}/delete", data={"confirm": "yes"}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert browser(app).post(f"/account/sources/{item}/delete", data={"confirm": "yes"}).status_code == 401
    assert anna.get(f"/blob/{item}").status_code == 200
    assert "mine" in anna.get("/account").text
    assert anna.post(f"/account/sources/{item}/delete", data={"confirm": "yes"}).status_code == 303
    assert anna.get(f"/blob/{item}").status_code == 404
    assert MARK.encode() not in _everything(tmp_path / "accounts")


def test_deleting_the_account_removes_everything(tmp_path):
    app, mailer, _ = make_app(tmp_path)
    anna, ben = sign_up(app, mailer, "anna@example.org"), sign_up(app, mailer, "ben@example.org")
    anna.post("/ingest", data={"source_id": "mine", "text": MARK})
    second_device = browser(app)
    second_device.post("/login", data={"username": "anna@example.org", "password": "password-123"})
    wrong = anna.post("/account/delete", data={"confirm_name": "anna@example.org", "password": "nope"})
    assert wrong.status_code == 400
    assert anna.post("/account/delete", data={"confirm_name": "ben@example.org", "password": "password-123"}).status_code == 400
    assert anna.post("/account/delete", data={"confirm_name": "anna@example.org", "password": "password-123"}).status_code == 200
    everything = _everything(tmp_path / "accounts")
    assert MARK.encode() not in everything and b"anna@example.org" not in everything and b"ben@example.org" in everything
    assert second_device.get("/account").status_code == 303
    assert ben.get("/account").status_code == 200
    sign_up(app, mailer, "anna@example.org")  # the address is free again


def test_account_without_password_needs_a_recent_sign_in(tmp_path, monkeypatch):
    app, _, idp = make_app(tmp_path)
    c, _, _ = external(app, idp)
    from dhra.web import auth_routes

    real = time.time
    monkeypatch.setattr(auth_routes.time, "time", lambda: real() + 3600)
    assert c.post("/account/delete", data={"confirm_name": "eva@unibe.ch"}).status_code == 400
    monkeypatch.undo()
    assert c.post("/account/delete", data={"confirm_name": "eva@unibe.ch"}).status_code == 200


def test_late_writes_cannot_bring_a_deleted_store_back(tmp_path):
    store = AccountStore(tmp_path)
    account = store.create_account("temp", "password-123")
    repo = DHRARepo(store.user_store_path(account.user_id))
    store.erase(account.user_id)
    with pytest.raises(OSError):
        repo.ingest_text("late upload", source_id="s")
    assert not (tmp_path / "users" / account.user_id).exists()


def test_connecting_needs_the_same_signed_in_person(tmp_path):
    app, mailer, idp = make_app(tmp_path)
    anna = sign_up(app, mailer, "anna@example.org")
    answer, started = connect(anna, idp)
    assert started.headers["set-cookie"].startswith("__Host-dhra_oidc=")
    anna.cookies.delete("dhra_session")  # someone logged out before the provider answered
    assert anna.get("/auth/google/callback", params=answer).status_code == 400
    assert AccountStore(tmp_path / "accounts").get_by_identity("google", "p-1") is None


def test_connecting_asks_for_the_password_again(tmp_path):
    app, mailer, idp = make_app(tmp_path)
    anna = sign_up(app, mailer, "anna@example.org")
    for password in ("", "wrong-password"):
        r = anna.post("/account/connect/google", data={"password": password})
        assert r.status_code == 400 and "set-cookie" not in r.headers and "provider-button" not in r.text
    # the plain sign-in address cannot be turned into a connecting one
    r = anna.get("/auth/google/start?link=1")
    q = parse_qs(urlsplit(r.headers["location"]).query)
    idp.nonce, idp.claims = q["nonce"][0], {"sub": "intruder"}
    anna.get("/auth/google/callback", params={"code": "c", "state": q["state"][0]})
    store = AccountStore(tmp_path / "accounts")
    assert not store.get_by_email("anna@example.org").identities
    assert browser(app).post("/account/connect/google", data={"password": "password-123"}).status_code == 401


def test_account_without_password_connects_only_after_a_recent_sign_in(tmp_path, monkeypatch):
    app, _, idp = make_app(tmp_path, provider_ids=("google", "switch"))
    c, _, _ = external(app, idp)
    from dhra.web import auth_routes

    real = time.time
    monkeypatch.setattr(auth_routes.time, "time", lambda: real() + 3600)
    assert c.post("/account/connect/switch").status_code == 400
    monkeypatch.undo()
    assert c.post("/account/connect/switch").status_code == 200


def apple_returns(app, answer, cookies):
    """Apple's POST (flow cookie only), then the GET it is forwarded to with
    whatever cookies the browser holds."""
    cross_site = browser(app)
    cross_site.cookies.set("__Host-dhra_oidc", cookies["__Host-dhra_oidc"])
    forwarded = cross_site.post("/auth/apple/callback", data=answer, headers={"Origin": "https://appleid.apple.com"})
    assert forwarded.status_code == 303
    top_level = browser(app)
    for name, value in cookies.items():
        top_level.cookies.set(name, value)
    return top_level.get(forwarded.headers["location"])


@pytest.mark.parametrize("ending", ["logout", "password-change"])
def test_a_session_that_ended_cannot_finish_connecting_even_through_apple(tmp_path, ending):
    app, mailer, idp = make_app(tmp_path, provider_ids=("apple",))
    anna = sign_up(app, mailer, "anna@example.org")
    answer, _ = connect(anna, idp, "apple")
    kept = dict(anna.cookies)  # copied before the session ends
    if ending == "logout":
        assert "__Host-dhra_oidc" in anna.post("/logout").headers.get("set-cookie", "")  # logout drops the flow
    else:
        time.sleep(1.1)
        store = AccountStore(tmp_path / "accounts")
        store.set_password(store.get_by_email("anna@example.org").user_id, "another-password")
    assert apple_returns(app, answer, kept).status_code == 400
    assert not AccountStore(tmp_path / "accounts").get_by_email("anna@example.org").identities


def test_connecting_through_apple_needs_the_session_that_asked(tmp_path):
    app, mailer, idp = make_app(tmp_path, provider_ids=("apple",))
    anna = sign_up(app, mailer, "anna@example.org")
    answer, _ = connect(anna, idp, "apple")
    flow_only = {"__Host-dhra_oidc": anna.cookies.get("__Host-dhra_oidc")}
    ben = sign_up(app, mailer, "ben@example.org")
    assert apple_returns(app, answer, flow_only).status_code == 400
    assert apple_returns(app, answer, {**flow_only, "dhra_session": ben.cookies.get("dhra_session")}).status_code == 400
    r = apple_returns(app, answer, dict(anna.cookies))
    assert r.status_code == 303 and "dhra_session=" not in r.headers.get("set-cookie", "")
    assert AccountStore(tmp_path / "accounts").get_by_email("anna@example.org").identities


def test_a_connected_sign_in_can_be_removed_and_its_sessions_end(tmp_path):
    app, mailer, idp = make_app(tmp_path)
    anna = sign_up(app, mailer, "eva@unibe.ch")
    answer, _ = connect(anna, idp)
    anna.get("/auth/google/callback", params=answer)
    other, r, _ = external(app, idp)
    assert r.status_code == 303 and other.get("/account").status_code == 200
    assert anna.post("/account/disconnect/google", data={"password": "wrong"}).status_code == 400
    time.sleep(1.1)
    r = anna.post("/account/disconnect/google", data={"password": "password-123"})
    assert r.status_code == 303 and anna.get("/account").status_code == 200
    assert other.get("/account").status_code == 303
    assert external(app, idp)[1].status_code == 409  # no longer a way in


def test_the_only_way_into_an_account_cannot_be_removed(tmp_path):
    app, _, idp = make_app(tmp_path, mail=False)
    c, _, _ = external(app, idp)
    assert c.post("/account/disconnect/google").status_code == 400
    assert c.get("/account").status_code == 200


def test_login_reads_the_registry_once_and_limits_per_account(tmp_path, monkeypatch):
    store = AccountStore(tmp_path)
    store.create_email_account("anna@example.org", "password-123")
    reads = []
    real = store._fold
    monkeypatch.setattr(store, "_fold", lambda: reads.append(1) or real())
    for login in ("anna@example.org", "nobody@example.org", "nobody"):
        reads.clear()
        with pytest.raises(AccountsError):
            store.authenticate(login, "wrong-password")
        assert len(reads) == 1, login


def test_access_log_hides_links_and_codes():
    import logging

    from dhra.web.auth_routes import RedactSecretsInAccessLog

    record = logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("1.2.3.4:5", "GET", "/password/reset?token=abc.def&x=1", "1.1", 200), None)
    RedactSecretsInAccessLog().filter(record)
    assert record.getMessage() == '1.2.3.4:5 - "GET /password/reset?token=[hidden]&x=1 HTTP/1.1" 200'


# --- who is admitted through SWITCH -----------------------------------------

SWITCH_ENV = {"DHRA_SWITCH_CLIENT_ID": "client-1", "DHRA_SWITCH_CLIENT_SECRET": "s3cret", "DHRA_SWITCH_ISSUER": "https://id.example"}


def switch_app(tmp_path, affiliations):
    idp = FakeProvider()
    providers = providers_from_env({**SWITCH_ENV, "DHRA_SWITCH_AFFILIATIONS": affiliations})
    app = build_app(DHRARepo(tmp_path / "shared"), accounts_dir=tmp_path / "accounts", session_secret=SECRET,
                    public_url=SITE, sign_in_providers=providers, oidc_client=OIDCClient(idp))
    return app, idp


def attempt(app, idp, claimed, *, in_userinfo=True):
    person = {"sub": "p-9"}
    attributes = {} if claimed is None else {"swissEduIDLinkedAffiliation": claimed}
    idp.claims = {**person, "email": "p@example.org", "email_verified": True, **({} if in_userinfo else attributes)}
    idp.userinfo = {**person, **(attributes if in_userinfo else {})}
    return external(app, idp, "switch")


@pytest.mark.parametrize("claimed", [["staff@unibe.ch", "member@unibe.ch"], ["Student@UNIBE.ch"], "member@unibe.ch"])
@pytest.mark.parametrize("in_userinfo", [True, False])
def test_members_of_the_university_are_admitted(tmp_path, claimed, in_userinfo):
    app, idp = switch_app(tmp_path, "unibe.ch")
    c, r, q = attempt(app, idp, claimed, in_userinfo=in_userinfo)
    assert r.status_code == 303 and c.get("/account").status_code == 200
    assert "https://eduid.ch/scope/userinfo.read" in q["scope"][0].split()


@pytest.mark.parametrize("claimed", [
    None, [], ["member@uzh.ch"], ["alum@unibe.ch"], ["affiliate@unibe.ch"], ["member@unibe.ch.evil.example"],
    ["member@students-unibe.ch"], ["unibe.ch"], ["member@"], [7], {"member@unibe.ch": True},
])
def test_everyone_else_is_refused_and_gets_no_account(tmp_path, claimed):
    app, idp = switch_app(tmp_path, "unibe.ch")
    c, r, _ = attempt(app, idp, claimed)
    assert r.status_code == 403 and "unibe.ch" in r.text and c.get("/account").status_code == 303
    assert AccountStore(tmp_path / "accounts").get_by_identity("switch", "p-9") is None


def test_the_affiliation_is_checked_at_every_sign_in(tmp_path):
    app, idp = switch_app(tmp_path, "unibe.ch")
    assert attempt(app, idp, ["staff@unibe.ch"])[1].status_code == 303
    assert attempt(app, idp, ["alum@unibe.ch"])[1].status_code == 403  # has left


def test_other_choices_for_who_is_admitted(tmp_path):
    app, idp = switch_app(tmp_path / "any", "*")
    assert attempt(app, idp, ["student@uzh.ch"])[1].status_code == 303
    app, idp = switch_app(tmp_path / "any2", "*")
    assert attempt(app, idp, None)[1].status_code == 403  # an edu-ID without a university
    app, idp = switch_app(tmp_path / "two", "unibe.ch, uzh.ch")
    assert attempt(app, idp, ["student@uzh.ch"])[1].status_code == 303
    app, idp = switch_app(tmp_path / "all", "anyone")
    _, r, q = attempt(app, idp, None)
    assert r.status_code == 303 and q["scope"] == ["openid email profile"]


@pytest.mark.parametrize("bad", ["", " , ", "anyone,unibe.ch", "member@unibe.ch", "unibe"])
def test_switch_needs_an_explicit_and_sensible_choice(bad):
    with pytest.raises(ValueError):
        providers_from_env({**SWITCH_ENV, "DHRA_SWITCH_AFFILIATIONS": bad})


def test_user_name_sign_up_can_be_kept_off_before_switch_is_set_up(tmp_path, monkeypatch):
    monkeypatch.setenv("DHRA_SIGNUP_USERNAME", "0")
    app = build_app(DHRARepo(tmp_path / "s"), accounts_dir=tmp_path / "a")
    c = browser(app)
    assert 'action="/signup"' not in c.get("/signup").text
    r = c.post("/signup", data={"username": "x", "password": "password-123", "password_confirm": "password-123"})
    assert r.status_code == 403
