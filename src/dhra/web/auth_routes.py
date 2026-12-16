"""Sign-up by e-mail or external provider, password reset, and the account
page with its delete functions. Registered by `dhra.web.app.build_app`.

E-mail sign-up stores nothing until the address is proven: the first step
only mails a signed link; the account is created when the person opens it and
chooses a password. The answer to "send me a link" is the same whether or not
the address has an account, so the form cannot be used to find out who does.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode, urlsplit

from fastapi import BackgroundTasks, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from itsdangerous import BadData, URLSafeTimedSerializer

from dhra.accounts import Account, AccountsError, AccountStore, check_password, normalise_email, verify_password
from dhra.erasure import claims_citing, erase_drafts, erase_item
from dhra.repo import DHRARepo
from dhra.web.i18n import translate
from dhra.web.limits import MB, Usage
from dhra.web.mailer import Mailer
from dhra.web.oidc import NotAMember, OIDCClient, OIDCError, Provider, membership_gate
from dhra.web.security import AttemptLimiter
from dhra.web.session import SESSION_COOKIE, signing_keys

log = logging.getLogger(__name__)

_SECRET_QUERY = re.compile(r"([?&](?:token|code|state|q)=)[^&\s\"]+")


class RedactSecretsInAccessLog(logging.Filter):
    """The server's request log would otherwise keep mailed links (whoever
    reads it could use one before its owner does) and sign-in codes."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(_SECRET_QUERY.sub(r"\1[hidden]", v) if isinstance(v, str) else v for v in record.args)
        return True


def _hide_secrets_in_access_log() -> None:
    access = logging.getLogger("uvicorn.access")
    if not any(isinstance(f, RedactSecretsInAccessLog) for f in access.filters):
        access.addFilter(RedactSecretsInAccessLog())

FLOW_COOKIE = "dhra_oidc"
FLOW_MAX_AGE = 10 * 60
SIGNUP_LINK_MAX_AGE = 24 * 60 * 60
RESET_LINK_MAX_AGE = 60 * 60
# an account without a password confirms deleting itself, or connecting another sign-in, by having signed in this recently
RECENT_SIGN_IN = 15 * 60


def forget_sign_in_flow(resp: Response) -> None:
    """Drops a started, unfinished provider sign-in (used on logout)."""
    resp.delete_cookie(f"__Host-{FLOW_COOKIE}", path="/", secure=True, httponly=True)
    resp.delete_cookie(FLOW_COOKIE, path="/", httponly=True)


def public_url_from_env_value(raw: str) -> str:
    """The site's own address, used in mailed links and provider redirects
    (never taken from a request's Host header, which the sender controls)."""
    url = raw.strip().rstrip("/")
    parts = urlsplit(url)
    local = parts.hostname in ("localhost", "127.0.0.1", "testserver")
    if not parts.netloc or parts.path or not (parts.scheme == "https" or (parts.scheme == "http" and local)):
        raise ValueError("DHRA_PUBLIC_URL must be the site's address, such as https://dhra.example.org")
    return url


@dataclass
class AuthContext:
    store: AccountStore
    secret: str
    templates: Any
    ctx: Callable[..., dict]
    current_user: Callable[[Request], Account | None]
    signed_in_at: Callable[[Request], float]
    session_id: Callable[[Request], str]
    # the account, if that session of it has neither been logged out nor overtaken by a password change
    session_alive: Callable[[str, str, float], Account | None]
    start_session: Callable[[Response, Account, Request], Response]
    lang: Callable[[Request], str]
    client_ip: Callable[[Request], str]
    cookie_secure: Callable[[Request], bool]
    user_repo: Callable[[Account], DHRARepo]
    forget_user: Callable[[str], None]
    signup_closed: bool
    public_url: str | None
    mailer: Mailer | None
    providers: dict[str, Provider]
    oidc: OIDCClient
    usage: Usage


def register_auth_routes(app: FastAPI, a: AuthContext) -> None:
    signup_links = URLSafeTimedSerializer(signing_keys(a.secret), salt="dhra-signup-link")
    reset_links = URLSafeTimedSerializer(signing_keys(a.secret), salt="dhra-reset-link")
    flows = URLSafeTimedSerializer(signing_keys(a.secret), salt="dhra-oidc-flow")
    _hide_secrets_in_access_log()
    # generous per address: a whole seminar room can share one
    mail_ip_limiter = AttemptLimiter(30, 60 * 60)
    mail_address_limiter = AttemptLimiter(3, 60 * 60)

    def page(request: Request, template: str, status: int = 200, **extra: Any) -> HTMLResponse:
        return a.templates.TemplateResponse(request, template, a.ctx("", request, **extra), status_code=status)

    def message(request: Request, key: str, status: int = 200, **values: Any) -> HTMLResponse:
        return page(request, "message.html", status, message=translate(a.lang(request), key, **values))

    def need_mail() -> Mailer:
        if a.mailer is None or a.public_url is None:
            raise HTTPException(status_code=404, detail="E-mail sign-in is not set up on this server.")
        return a.mailer

    def fingerprint(account: Account) -> str:
        # changes with the password, so a used (or overtaken) reset link stops working
        return hashlib.sha256(account.password_hash.encode()).hexdigest()[:16]

    def send(mailer: Mailer, to: str, subject: str, body: str) -> None:
        try:
            mailer.send(to, subject, body)
        except Exception as exc:  # noqa: BLE001 - runs after the response; the log is the only place left to say it
            log.error("sending mail failed: %s", type(exc).__name__)

    def mail_reset_link(tasks: BackgroundTasks, lang: str, account: Account) -> None:
        if membership_gate(account.identities, a.providers):
            return  # this account signs in through its institution only
        token = reset_links.dumps({"id": account.user_id, "fp": fingerprint(account)})
        tasks.add_task(send, need_mail(), account.email, str(translate(lang, "mail.reset_subject").unescape()),
                       translate(lang, "mail.reset_body").unescape() + f"\n\n{a.public_url}/password/reset?token={token}\n")

    def throttled(request: Request, email: str) -> HTMLResponse | None:
        """Too many requests from one place is said out loud; too many for one
        address is silent (the usual answer, no mail)."""
        ip = a.client_ip(request)
        if mail_ip_limiter.blocked(ip):
            return message(request, "auth.too_many", 429)
        mail_ip_limiter.record(ip)
        if mail_address_limiter.blocked(email):
            return message(request, "auth.link_sent")
        mail_address_limiter.record(email)
        return None

    # --- e-mail sign-up -----------------------------------------------------

    @app.post("/signup/email", response_model=None)
    def signup_email(request: Request, tasks: BackgroundTasks, email: str = Form(...)) -> HTMLResponse:
        mailer = need_mail()
        if a.signup_closed:
            raise HTTPException(status_code=403, detail="Sign-up is closed on this deployment.")
        address = normalise_email(email)
        if address is None:
            return message(request, "auth.bad_email", 400)
        if refusal := throttled(request, address):
            return refusal
        # asked and counted before looking the address up, so that neither the answer nor the budget tells whether it
        # has an account
        if not a.usage.signup_mail(a.client_ip(request)):
            return message(request, "auth.signup_limit", 429)
        lang = a.lang(request)
        existing = a.store.get_by_email(address)
        if existing is not None:
            mail_reset_link(tasks, lang, existing)
        else:
            token = signup_links.dumps({"email": address})
            tasks.add_task(send, mailer, address, str(translate(lang, "mail.signup_subject").unescape()),
                           translate(lang, "mail.signup_body").unescape() + f"\n\n{a.public_url}/signup/confirm?token={token}\n")
        return message(request, "auth.link_sent")

    def read_signup(token: str) -> str | None:
        try:
            address = signup_links.loads(token, max_age=SIGNUP_LINK_MAX_AGE)["email"]
        except (BadData, KeyError, TypeError):
            return None
        return None if a.store.get_by_email(address) is not None else address

    def read_reset(token: str) -> Account | None:
        try:
            data = reset_links.loads(token, max_age=RESET_LINK_MAX_AGE)
            account = a.store.get_by_id(data["id"])
            if account is None or membership_gate(account.identities, a.providers):
                return None  # also a link mailed before the account was connected to its institution
            return account if data["fp"] == fingerprint(account) else None
        except (BadData, KeyError, TypeError):
            return None

    def password_form(request: Request, action: str, token: str, email: str, error: str | None = None) -> HTMLResponse:
        return page(request, "set_password.html", action=action, token=token, email=email, error=error)

    @app.get("/signup/confirm", response_class=HTMLResponse, response_model=None)
    def signup_confirm_form(request: Request, token: str = "") -> HTMLResponse:
        need_mail()
        if a.signup_closed:
            raise HTTPException(status_code=403, detail="Sign-up is closed on this deployment.")
        address = read_signup(token)
        return message(request, "auth.link_invalid", 400) if address is None else password_form(request, "/signup/confirm", token, address)

    @app.post("/signup/confirm", response_model=None)
    def signup_confirm(request: Request, token: str = Form(...), password: str = Form(...), password_confirm: str = Form(...)) -> Response:
        need_mail()
        if a.signup_closed:
            raise HTTPException(status_code=403, detail="Sign-up is closed on this deployment.")
        address = read_signup(token)
        if address is None:
            return message(request, "auth.link_invalid", 400)
        if password != password_confirm:
            return password_form(request, "/signup/confirm", token, address, "Passwords don't match.")
        try:
            check_password(password)
            with a.usage.new_account() as allowed:
                if not allowed:
                    return message(request, "auth.signup_limit", 429)
                account = a.store.create_email_account(address, password)
        except AccountsError as exc:
            return password_form(request, "/signup/confirm", token, address, str(exc))
        return a.start_session(RedirectResponse("/", status_code=303), account, request)

    # --- forgotten password -------------------------------------------------

    @app.get("/password/forgot", response_class=HTMLResponse)
    def forgot_form(request: Request) -> HTMLResponse:
        need_mail()
        return page(request, "forgot_password.html")

    @app.post("/password/forgot", response_model=None)
    def forgot(request: Request, tasks: BackgroundTasks, email: str = Form(...)) -> HTMLResponse:
        need_mail()
        address = normalise_email(email)
        if address is None:
            return message(request, "auth.bad_email", 400)
        if refusal := throttled(request, address):
            return refusal
        account = a.store.get_by_email(address)
        if account is not None:
            mail_reset_link(tasks, a.lang(request), account)
        return message(request, "auth.link_sent")

    @app.get("/password/reset", response_class=HTMLResponse, response_model=None)
    def reset_form(request: Request, token: str = "") -> HTMLResponse:
        need_mail()
        account = read_reset(token)
        return message(request, "auth.link_invalid", 400) if account is None else password_form(request, "/password/reset", token, account.email or account.username)

    @app.post("/password/reset", response_model=None)
    def reset(request: Request, token: str = Form(...), password: str = Form(...), password_confirm: str = Form(...)) -> Response:
        need_mail()
        account = read_reset(token)
        if account is None:
            return message(request, "auth.link_invalid", 400)
        name = account.email or account.username
        if password != password_confirm:
            return password_form(request, "/password/reset", token, name, "Passwords don't match.")
        try:
            check_password(password)
            a.store.set_password(account.user_id, password)
        except AccountsError as exc:
            return password_form(request, "/password/reset", token, name, str(exc))
        return a.start_session(RedirectResponse("/", status_code=303), a.store.get_by_id(account.user_id), request)

    # --- external providers -------------------------------------------------

    def provider_or_404(provider_id: str) -> Provider:
        provider = a.providers.get(provider_id)
        if provider is None or a.public_url is None:
            raise HTTPException(status_code=404, detail="This sign-in method is not set up on this server.")
        return provider

    def redirect_uri(provider: Provider) -> str:
        return f"{a.public_url}/auth/{provider.id}/callback"

    def flow_cookie(secure: bool) -> str:
        # "__Host-": the browser refuses such a cookie from a neighbouring host of the same domain, so nobody else
        # on the university's domain can plant a sign-in state here
        return f"__Host-{FLOW_COOKIE}" if secure else FLOW_COOKIE

    def begin(request: Request, provider: Provider, **link: Any) -> tuple[str, Callable[[Response], Response]]:
        """The provider's address for a new sign-in, and what remembers it in
        this browser. Raises OIDCError."""
        flow = {"p": provider.id, "state": secrets.token_urlsafe(24), "nonce": secrets.token_urlsafe(24),
                "verifier": secrets.token_urlsafe(48), **link}
        try:
            url = a.oidc.authorization_url(provider, redirect_uri=redirect_uri(provider), state=flow["state"],
                                           nonce=flow["nonce"], verifier=flow["verifier"])
        except KeyError as exc:
            raise OIDCError(f"discovery document lacks {exc}") from exc
        # a cross-site POST (Apple) only carries cookies marked SameSite=None, which must also be Secure
        secure = True if provider.form_post else a.cookie_secure(request)

        def remember(resp: Response) -> Response:
            resp.set_cookie(flow_cookie(secure), flows.dumps(flow), max_age=FLOW_MAX_AGE, httponly=True, path="/",
                            samesite="none" if provider.form_post else "lax", secure=secure)
            return resp

        return url, remember

    @app.get("/auth/{provider_id}/start", response_model=None)
    def auth_start(request: Request, provider_id: str) -> Response:
        provider = provider_or_404(provider_id)
        try:
            url, remember = begin(request, provider)
        except OIDCError as exc:
            log.warning("%s sign-in unavailable: %s", provider.id, exc)
            return message(request, "auth.provider_failed", 502, provider=provider.label)
        return remember(RedirectResponse(url, status_code=303))

    def finish(request: Request, tasks: BackgroundTasks, provider_id: str, code: str, state: str, error: str) -> Response:
        provider = provider_or_404(provider_id)
        secure = True if provider.form_post else a.cookie_secure(request)
        try:
            flow = flows.loads(request.cookies.get(flow_cookie(secure), ""), max_age=FLOW_MAX_AGE)
        except BadData:
            flow = None

        def done(resp: Response) -> Response:
            # one attempt per started sign-in
            resp.delete_cookie(flow_cookie(secure), path="/", secure=secure, httponly=True,
                               samesite="none" if provider.form_post else "lax")
            return resp

        if (error or not code or not isinstance(flow, dict) or flow.get("p") != provider.id
                or not secrets.compare_digest(str(flow.get("state", "")).encode(), state.encode())):
            return done(message(request, "auth.provider_failed", 400, provider=provider.label))
        try:
            identity = a.oidc.identify(provider, code=code, redirect_uri=redirect_uri(provider),
                                       nonce=flow["nonce"], verifier=flow["verifier"])
        except NotAMember as exc:
            log.warning("%s sign-in refused: %s", provider.id, exc)
            return done(message(request, "auth.not_member", 403, allowed=", ".join(sorted(provider.affiliations - {"*"})) or "SWITCH"))
        except (OIDCError, KeyError) as exc:
            log.warning("%s sign-in failed: %s", provider.id, exc)
            return done(message(request, "auth.provider_failed", 400, provider=provider.label))
        try:
            if flow.get("link"):
                # the provider must come back to the very session that asked, and that session must still stand
                account = a.session_alive(flow["link"], flow["sid"], flow["issued"])
                if account is None or a.current_user(request) is None or a.session_id(request) != flow["sid"]:
                    return done(message(request, "auth.provider_failed", 400, provider=provider.label))
                new = (provider.id, identity.subject) not in account.identities
                a.store.link_identity(account.user_id, provider.id, identity.subject)
                if new and account.email and a.mailer is not None:
                    lang = a.lang(request)
                    tasks.add_task(send, a.mailer, account.email, str(translate(lang, "mail.linked_subject").unescape()),
                                   translate(lang, "mail.linked_body", provider=provider.label).unescape() + f"\n\n{a.public_url}/account\n")
                # no new session: connecting is not signing in
                return done(RedirectResponse("/account?done=connected", status_code=303))
            account = a.store.get_by_identity(provider.id, identity.subject)
            if account is not None and (gate := membership_gate(account.identities, a.providers)) and provider.id not in gate:
                allowed = {d for pid in gate for d in a.providers[pid].affiliations} - {"*"}
                return done(message(request, "auth.not_member", 403, allowed=", ".join(sorted(allowed)) or "SWITCH"))
            if account is None:
                if a.signup_closed:
                    return done(message(request, "auth.signup_closed", 403))
                if identity.email and a.store.get_by_email(identity.email) is not None:
                    return done(message(request, "auth.email_taken", 409, provider=provider.label))
                with a.usage.new_account() as allowed:
                    if not allowed:
                        return done(message(request, "auth.signup_limit", 429))
                    account = a.store.create_external_account(provider.id, identity.subject, identity.email)
        except AccountsError as exc:
            return done(page(request, "message.html", 409, message=str(exc)))
        return done(a.start_session(RedirectResponse("/", status_code=303), account, request))

    @app.get("/auth/{provider_id}/callback", response_model=None)
    def auth_callback(request: Request, tasks: BackgroundTasks, provider_id: str, code: str = "", state: str = "", error: str = "") -> Response:
        return finish(request, tasks, provider_id, code, state, error)

    @app.post("/auth/{provider_id}/callback", response_model=None)
    def auth_callback_post(provider_id: str, code: str = Form(""), state: str = Form(""), error: str = Form("")) -> Response:
        # Apple's cross-site POST arrives without the session cookie. Nothing is decided here: the browser is sent on
        # with an ordinary GET, which carries it, and every provider is then handled the same way.
        provider = provider_or_404(provider_id)
        query = urlencode({k: v for k, v in (("code", code), ("state", state), ("error", error)) if v})
        return RedirectResponse(f"/auth/{provider.id}/callback?{query}", status_code=303)

    # --- the account page and deletion --------------------------------------

    def account_page(request: Request, user: Account, status: int = 200, error: str | None = None, done: str | None = None) -> HTMLResponse:
        repo = a.user_repo(user)
        events = list(repo.events.read_all())
        sources = [
            {"item_id": e["item_id"], "source_id": e["source_id"], "added": e["ts"][:10], "media_type": e["media_type"],
             "kilobytes": max(1, e["byte_length"] // 1024), "claims": len(claims_citing(events, e["item_id"]))}
            for e in events if e["type"] == "item.acquired"
        ]
        files, text = a.usage.stored(repo)
        limits, who = a.usage.limits, f"u:{user.user_id}"
        exempt = limits.exempts(user.user_id, user.email)

        def row(key: str, used: float, limit: int) -> tuple[str, float, str]:
            return key, used, str(limit) if limit and not exempt else "\u221e"

        quota = [
            row("account.usage_models", a.usage.used_by("llm", who), limits.llm_per_day),
            row("account.usage_speech", a.usage.used_by("speech", who), limits.speech_per_day),
            row("account.usage_files", round(files / MB, 1), limits.storage_mb),
            row("account.usage_text", round(text / MB, 1), limits.text_mb),
            row("account.usage_sources", len(sources), limits.sources),
        ]
        snapshot = a.usage.snapshot(who, exempt)
        return page(
            request, "account.html", status, user=user, sources=sources, quota=quota, snapshot=snapshot,
            n_drafts=sum(1 for e in events if e["type"] == "draft.created"),
            providers=[
                (pid, a.providers[pid].label if pid in a.providers else pid, any(i[0] == pid for i in user.identities))
                for pid in dict.fromkeys([*a.providers, *sorted(i[0] for i in user.identities)])
            ],
            error=error, done=done,
        )

    @app.get("/account", response_class=HTMLResponse, response_model=None)
    def account(request: Request, done: str = "") -> Response:
        user = a.current_user(request)
        if user is None:
            return RedirectResponse("/login", status_code=303)
        known = {"source": "account.source_deleted", "drafts": "account.drafts_deleted", "connected": "account.connected_now",
                 "disconnected": "account.disconnected_now"}
        return account_page(request, user, done=translate(a.lang(request), known[done]) if done in known else None)

    def require_user(request: Request) -> Account:
        user = a.current_user(request)
        if user is None:
            raise HTTPException(status_code=401, detail="Login required.")
        return user

    @app.post("/account/disconnect/{provider_id}", response_model=None)
    def disconnect(request: Request, provider_id: str, password: str = Form("")) -> Response:
        user = require_user(request)
        if refusal := not_reauthenticated(request, user, password):
            return refusal
        gate = membership_gate(user.identities, a.providers)
        if provider_id in gate:
            return account_page(request, user, 403, "This connection checks your institutional membership and cannot be "
                                "removed here. Ask the operator of this site.")
        try:
            a.store.unlink_provider(user.user_id, provider_id, can_mail_reset_link=a.mailer is not None)
        except AccountsError as exc:
            return account_page(request, user, 400, str(exc))
        # every session ended, this one included: give this browser a new one -- except where only a fresh
        # institutional sign-in may start a session, or a former member could renew one for ever
        if gate:
            return RedirectResponse("/login", status_code=303)
        return a.start_session(RedirectResponse("/account?done=disconnected", status_code=303), a.store.get_by_id(user.user_id), request)

    @app.post("/account/sign-out-everywhere", response_model=None)
    def sign_out_everywhere(request: Request) -> Response:
        user = require_user(request)
        a.store.revoke_sessions(user.user_id)
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(SESSION_COOKIE, secure=a.cookie_secure(request), httponly=True, samesite="lax")
        return resp

    @app.post("/account/sources/{item_id}/delete", response_model=None)
    def delete_source(request: Request, item_id: str, confirm: str = Form("")) -> Response:
        user = require_user(request)
        if confirm != "yes":
            return account_page(request, user, 400, translate(a.lang(request), "account.confirm_missing"))
        # only ever in the signed-in person's own store
        if not erase_item(a.user_repo(user), item_id=item_id, actor=user.username):
            raise HTTPException(status_code=404, detail="no such item")
        return RedirectResponse("/account?done=source", status_code=303)

    @app.post("/account/drafts/delete", response_model=None)
    def delete_drafts(request: Request, confirm: str = Form("")) -> Response:
        user = require_user(request)
        if confirm != "yes":
            return account_page(request, user, 400, translate(a.lang(request), "account.confirm_missing"))
        erase_drafts(a.user_repo(user), actor=user.username)
        return RedirectResponse("/account?done=drafts", status_code=303)

    password_limiter = AttemptLimiter(5, 15 * 60)

    def not_reauthenticated(request: Request, user: Account, password: str) -> HTMLResponse | None:
        """For what a borrowed session must not be able to do: the password,
        or for an account without one a sign-in a few minutes ago."""
        lang = a.lang(request)
        if user.password_hash:
            if password_limiter.blocked(user.user_id):
                return account_page(request, user, 429, translate(lang, "auth.too_many"))
            if len(password) > 1024 or not verify_password(password, user.password_hash):
                password_limiter.record(user.user_id)
                return account_page(request, user, 400, translate(lang, "account.wrong_password"))
        elif time.time() - a.signed_in_at(request) > RECENT_SIGN_IN:
            return account_page(request, user, 400, translate(lang, "account.sign_in_again"))
        return None

    @app.post("/account/connect/{provider_id}", response_model=None)
    def connect(request: Request, provider_id: str, password: str = Form("")) -> Response:
        user = require_user(request)
        provider = provider_or_404(provider_id)
        if refusal := not_reauthenticated(request, user, password):
            return refusal
        try:
            url, remember = begin(request, provider, link=user.user_id, sid=a.session_id(request), issued=a.signed_in_at(request))
        except OIDCError as exc:
            log.warning("%s sign-in unavailable: %s", provider.id, exc)
            return message(request, "auth.provider_failed", 502, provider=provider.label)
        # a page with a link, not a redirect: the site's policy keeps form submissions on this site
        return remember(page(request, "connect.html", url=url, provider=provider.label))

    @app.post("/account/delete", response_model=None)
    def delete_account(request: Request, confirm_name: str = Form(""), password: str = Form("")) -> Response:
        user = require_user(request)
        lang = a.lang(request)
        if confirm_name.strip().lower() != user.username.lower():
            return account_page(request, user, 400, translate(lang, "account.name_mismatch"))
        if refusal := not_reauthenticated(request, user, password):
            return refusal
        a.store.erase(user.user_id)
        a.forget_user(user.user_id)
        resp = message(request, "account.deleted")
        resp.delete_cookie(SESSION_COOKIE, secure=a.cookie_secure(request), httponly=True, samesite="lax")
        return resp
