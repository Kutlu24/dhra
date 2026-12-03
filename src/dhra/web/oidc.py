"""Sign-in through Google, Apple and SWITCH edu-ID (OpenID Connect,
authorization code flow).

A provider is offered only when its credentials are configured:

  DHRA_GOOGLE_CLIENT_ID, DHRA_GOOGLE_CLIENT_SECRET
  DHRA_SWITCH_CLIENT_ID, DHRA_SWITCH_CLIENT_SECRET   (DHRA_SWITCH_ISSUER)
  DHRA_SWITCH_AFFILIATIONS   required with SWITCH, because everyone can open an edu-ID account:
                             unibe.ch (one or several domains): current members, staff and students there
                             *        : current members, staff and students of any institution
                             anyone   : every edu-ID, with or without a university
  DHRA_APPLE_CLIENT_ID (the Services ID), DHRA_APPLE_TEAM_ID,
  DHRA_APPLE_KEY_ID, DHRA_APPLE_PRIVATE_KEY_FILE (the .p8 key)

University of Bern accounts sign in through SWITCH edu-ID. The affiliation is read from the claim
swissEduIDLinkedAffiliation (values such as "staff@unibe.ch"); the service has to be registered with SWITCH with
that attribute. It is checked at every sign-in.

The redirect address to register with each provider is
<DHRA_PUBLIC_URL>/auth/<google|switch|apple>/callback
"""

from __future__ import annotations

import base64
import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlencode

import jwt
import requests

_TIMEOUT = 15.0
_ID_TOKEN_ALGORITHMS = ["RS256", "RS384", "RS512", "ES256", "ES384", "PS256"]  # public-key only, never HS*/none

AFFILIATION_CLAIM = "swissEduIDLinkedAffiliation"
SWITCH_ATTRIBUTE_SCOPE = "https://eduid.ch/scope/userinfo.read"
# belonging to the institution now; not "alum", "affiliate" (guests of many kinds) or "library-walk-in"
_MEMBER_ROLES = frozenset({"member", "staff", "student", "faculty", "employee"})


class OIDCError(Exception):
    """Sign-in could not be completed. The message is for the server log."""


class NotAMember(OIDCError):
    """The person is who they say, but not in the circle this server admits."""


@dataclass(frozen=True)
class Identity:
    subject: str
    email: str | None  # only set when the provider says it verified the address


@dataclass(frozen=True)
class Provider:
    id: str
    label: str
    issuer: str
    client_id: str
    client_secret: str = ""
    # Apple has no fixed secret: it is a short-lived token signed with the developer's key
    apple_team_id: str = ""
    apple_key_id: str = ""
    apple_private_key: str = ""
    scope: str = "openid email profile"
    # empty: no condition. Otherwise institution domains, or "*" for any institution.
    affiliations: frozenset[str] = frozenset()

    def admits(self, claimed: object) -> bool:
        if not self.affiliations:
            return True
        values = claimed if isinstance(claimed, list) else [claimed]
        for value in values:
            if not isinstance(value, str):
                continue
            role, at, domain = value.strip().lower().partition("@")
            if at and domain and role in _MEMBER_ROLES and ("*" in self.affiliations or domain in self.affiliations):
                return True
        return False

    @property
    def form_post(self) -> bool:
        """Apple answers with a cross-site POST once e-mail is requested."""
        return self.id == "apple"


def providers_from_env(environ: dict[str, str] | None = None) -> dict[str, Provider]:
    env = os.environ if environ is None else environ

    def values(prefix: str, *names: str) -> list[str] | None:
        found = [env.get(f"DHRA_{prefix}_{n}", "").strip() for n in names]
        if not any(found):
            return None
        if not all(found):
            raise ValueError(f"incomplete sign-in settings: set all of {', '.join(f'DHRA_{prefix}_{n}' for n in names)}")
        return found

    out: dict[str, Provider] = {}
    if v := values("SWITCH", "CLIENT_ID", "CLIENT_SECRET"):
        issuer = env.get("DHRA_SWITCH_ISSUER", "").strip() or "https://login.eduid.ch/"
        wanted = {d.strip().lower() for d in env.get("DHRA_SWITCH_AFFILIATIONS", "").split(",") if d.strip()}
        if not wanted:
            raise ValueError("set DHRA_SWITCH_AFFILIATIONS: institution domains such as unibe.ch, * for any institution, "
                             "or anyone (everyone can open an edu-ID account)")
        if "anyone" in wanted:
            if len(wanted) > 1:
                raise ValueError("DHRA_SWITCH_AFFILIATIONS: 'anyone' cannot be combined with domains")
            wanted = set()
        elif any(d != "*" and ("@" in d or "." not in d) for d in wanted):
            raise ValueError("DHRA_SWITCH_AFFILIATIONS takes domains such as unibe.ch, or *, or anyone")
        scope = "openid email profile" + (f" {SWITCH_ATTRIBUTE_SCOPE}" if wanted else "")
        out["switch"] = Provider("switch", "SWITCH edu-ID / University of Bern", issuer, v[0], v[1], scope=scope,
                                 affiliations=frozenset(wanted))
    if v := values("GOOGLE", "CLIENT_ID", "CLIENT_SECRET"):
        out["google"] = Provider("google", "Google", "https://accounts.google.com", v[0], v[1])
    if v := values("APPLE", "CLIENT_ID", "TEAM_ID", "KEY_ID", "PRIVATE_KEY_FILE"):
        try:
            key = Path(v[3]).read_text()
        except OSError as exc:
            raise ValueError(f"cannot read DHRA_APPLE_PRIVATE_KEY_FILE: {exc}") from exc
        out["apple"] = Provider("apple", "Apple", "https://appleid.apple.com", v[0], apple_team_id=v[1],
                                apple_key_id=v[2], apple_private_key=key, scope="openid email")
    return out


def membership_gate(identities: object, providers: dict[str, "Provider"]) -> frozenset[str]:
    """The membership-checking providers this account is connected to. If there
    are any, only they may sign it in: a password, a mailed link or another
    provider would let someone back in who is no longer a member."""
    return frozenset(pid for pid, _subject in identities if pid in providers and providers[pid].affiliations)


def pkce_challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


class OIDCClient:
    def __init__(self, session: requests.Session | None = None):
        self.session = session or requests.Session()
        self._discovery: dict[str, tuple[float, dict]] = {}

    def _json(self, method: str, url: str, **kwargs) -> dict:
        if not url.startswith("https://"):
            raise OIDCError(f"refusing non-https address {url!r}")
        try:
            resp = self.session.request(method, url, timeout=_TIMEOUT, allow_redirects=False, **kwargs)
            if resp.status_code != 200:
                raise OIDCError(f"{url} answered {resp.status_code}")
            data = resp.json()
        except (requests.exceptions.RequestException, ValueError) as exc:
            raise OIDCError(f"{url}: {type(exc).__name__}") from exc
        if not isinstance(data, dict):
            raise OIDCError(f"{url}: unexpected answer")
        return data

    def discovery(self, provider: Provider) -> dict:
        cached = self._discovery.get(provider.issuer)
        if cached and cached[0] > time.monotonic():
            return cached[1]
        data = self._json("GET", provider.issuer.rstrip("/") + "/.well-known/openid-configuration")
        if str(data.get("issuer", "")).rstrip("/") != provider.issuer.rstrip("/"):
            raise OIDCError("discovery document names a different issuer")
        self._discovery[provider.issuer] = (time.monotonic() + 3600, data)
        return data

    def authorization_url(self, provider: Provider, *, redirect_uri: str, state: str, nonce: str, verifier: str) -> str:
        params = {
            "response_type": "code", "client_id": provider.client_id, "redirect_uri": redirect_uri,
            "scope": provider.scope, "state": state, "nonce": nonce,
        }
        if provider.form_post:
            params["response_mode"] = "form_post"
        else:
            params |= {"code_challenge": pkce_challenge(verifier), "code_challenge_method": "S256"}
        return self.discovery(provider)["authorization_endpoint"] + "?" + urlencode(params, quote_via=quote)

    def _client_secret(self, provider: Provider) -> str:
        if not provider.apple_private_key:
            return provider.client_secret
        now = int(time.time())
        return jwt.encode(
            {"iss": provider.apple_team_id, "iat": now, "exp": now + 300, "aud": provider.issuer, "sub": provider.client_id},
            provider.apple_private_key, algorithm="ES256", headers={"kid": provider.apple_key_id},
        )

    def identify(self, provider: Provider, *, code: str, redirect_uri: str, nonce: str, verifier: str) -> Identity:
        """Trades the code for an ID token and checks it: signature, issuer,
        audience, expiry and the nonce this sign-in started with."""
        config = self.discovery(provider)
        data = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri}
        auth = None
        methods = config.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
        if "client_secret_post" in methods:
            data |= {"client_id": provider.client_id, "client_secret": self._client_secret(provider)}
        else:
            auth = (quote(provider.client_id, safe=""), quote(self._client_secret(provider), safe=""))
        if not provider.form_post:
            data["code_verifier"] = verifier
        tokens = self._json("POST", config["token_endpoint"], data=data, auth=auth, headers={"Accept": "application/json"})
        claims = self._verify(provider, config, str(tokens.get("id_token", "")), nonce)
        # some providers put the address, and SWITCH by default the affiliation, only into the userinfo answer
        wanted = ["email", *([AFFILIATION_CLAIM] if provider.affiliations else [])]
        if any(c not in claims for c in wanted) and config.get("userinfo_endpoint") and tokens.get("access_token"):
            info = self._json("GET", config["userinfo_endpoint"], headers={"Authorization": f"Bearer {tokens['access_token']}"})
            if info.get("sub") != claims["sub"]:
                raise OIDCError("userinfo answered for a different person")
            if "email" not in claims:
                claims = {**claims, "email": info.get("email"), "email_verified": info.get("email_verified")}
            if AFFILIATION_CLAIM not in claims:
                claims = {**claims, AFFILIATION_CLAIM: info.get(AFFILIATION_CLAIM)}
        if not provider.admits(claims.get(AFFILIATION_CLAIM)):
            # said in the log without naming the person: an empty claim usually means the registration lacks it
            detail = "no affiliation was released" if not claims.get(AFFILIATION_CLAIM) else "no admitted affiliation"
            raise NotAMember(detail)
        verified = claims.get("email_verified") in (True, "true")  # Apple sends the string
        email = claims.get("email")
        return Identity(str(claims["sub"]), email if verified and isinstance(email, str) else None)

    def _verify(self, provider: Provider, config: dict, token: str, nonce: str) -> dict:
        try:
            header = jwt.get_unverified_header(token)
            keys = self._json("GET", config["jwks_uri"]).get("keys") or []
            matching = [k for k in keys if k.get("kid") == header.get("kid") and k.get("use", "sig") == "sig"]
            if len(matching) != 1:
                raise OIDCError("no single signing key matches the ID token")
            if header.get("alg") not in _ID_TOKEN_ALGORITHMS:
                raise OIDCError("ID token is signed with an algorithm that is not accepted")
            key = jwt.PyJWK.from_dict(matching[0], algorithm=header["alg"])
            claims = jwt.decode(
                token, key.key, algorithms=[header["alg"]], audience=provider.client_id, issuer=config["issuer"],
                leeway=60, options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except (jwt.PyJWTError, ValueError, KeyError) as exc:
            raise OIDCError(f"ID token rejected: {type(exc).__name__}") from exc
        if not nonce or claims.get("nonce") != nonce:
            raise OIDCError("ID token does not belong to this sign-in")
        audience = claims["aud"]
        if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != provider.client_id:
            raise OIDCError("ID token was issued to another application")
        if not claims.get("sub"):
            raise OIDCError("ID token names no person")
        return claims
