"""Accounts and private workspaces.

Same append-only-log discipline as the corpus itself (`dhra.store.events`)
applied to a genuinely separate concern: WHO can access a workspace, not
WHAT they researched. `accounts.jsonl` lives next to (not inside) any
corpus store -- one `AccountStore` per deployment, one `DHRARepo` store
directory per account (`AccountStore.user_store_path`).

Password hashing is stdlib PBKDF2-HMAC-SHA256 (`hashlib.pbkdf2_hmac`),
not a new dependency -- matches this project's established low-dependency
style (see `dhra.evidence`'s module docstring for the same reasoning
applied elsewhere). 600_000 iterations follows OWASP's 2023 PBKDF2-SHA256
guidance.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import shutil
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path

from dhra.store.events import EventLog
from dhra.ulid import new_ulid

_ACCOUNT_EVENT_TYPES = frozenset(
    {"account.created", "account.password_set", "account.identity_linked", "account.identity_unlinked", "account.erased", "account.session_ended",
     "account.sessions_revoked", "account.academic_set", "account.role_set"}
)
_PBKDF2_ITERATIONS = 600_000
_MAX_USERNAME, _MAX_PASSWORD, _MAX_EMAIL = 64, 1024, 254
# deliberately strict: no spaces, quotes, brackets or separators that could mean something in a mail header
_EMAIL_RE = re.compile(r'^[^@\s<>"\',;:\\()\[\]]+@[^@\s<>"\',;:\\()\[\]]+\.[^@\s<>"\',;:\\()\[\].0-9]{2,}$')


def normalise_email(raw: str) -> str | None:
    """The form an address is stored and compared in, or None if it is not one."""
    email = raw.strip().lower()
    return email if len(email) <= _MAX_EMAIL and email.isprintable() and _EMAIL_RE.match(email) else None


def check_password(password: str) -> None:
    if len(password) < 8:
        raise AccountsError("Password must be at least 8 characters.")
    if len(password) > _MAX_PASSWORD:
        raise AccountsError(f"Password must be at most {_MAX_PASSWORD} characters.")


class AccountsError(Exception):
    """A real, user-facing account failure (duplicate username, bad
    login) -- callers show this message directly, it's never a stand-in
    for an internal bug."""


@dataclass(frozen=True)
class Account:
    user_id: str
    username: str
    password_hash: str  # "" for an account that only signs in through an external provider
    created_at: datetime
    email: str | None = None  # only ever an address whose ownership was proven
    identities: frozenset[tuple[str, str]] = frozenset()  # (provider, that provider's user id)
    sessions_valid_from: float = 0.0  # sessions issued before this are no longer valid
    academic: bool = False  # admitted by the operator to the institution's models
    role: str = ""  # student, researcher or educator; what the home page puts first, grants nothing

    @property
    def tier(self) -> str:
        """"academic" or "student": which share of the usage limits this account gets. One fact: admitted to the institution's
        models (`academic`) or not; the operator sets it with `dhra user-tier`."""
        return "academic" if self.academic else "student"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algo, iterations_s, salt_hex, digest_hex = password_hash.split("$")
    except ValueError:
        return False
    if algo != "pbkdf2_sha256":
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations_s))
    return hmac.compare_digest(digest.hex(), digest_hex)


_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


class AccountStore:
    """`accounts_dir` holds `accounts.jsonl` (the account registry) and
    `users/<user_id>/store/` (one DHRARepo root per account, same shape
    as any other DHRARepo store -- see `dhra.repo.DHRARepo.__init__`)."""

    def __init__(self, accounts_dir: str | Path):
        self.accounts_dir = Path(accounts_dir)
        self.events = EventLog(self.accounts_dir / "accounts.jsonl", allowed_types=_ACCOUNT_EVENT_TYPES)
        self.users_dir = self.accounts_dir / "users"
        # "is this name still free?" and "take it" must be one step, or simultaneous sign-ups all succeed
        self._write_lock = threading.RLock()
        self._cache: tuple[tuple, list[dict]] | None = None

    def _log(self) -> list[dict]:
        """The registry's events, read again only when the file changed (also
        by another process, such as the command line). Every request asks."""
        try:
            stat = self.events.path.stat()
        except FileNotFoundError:
            return []
        key = (stat.st_ino, stat.st_size, stat.st_mtime_ns)
        cached = self._cache
        if cached is None or cached[0] != key:
            cached = self._cache = (key, list(self.events.read_all()))
        return cached[1]

    def revoke_sessions(self, user_id: str) -> None:
        """Signs the account out everywhere."""
        with self._write_lock:
            if self.get_by_id(user_id) is None:
                raise AccountsError("No such account.")
            self.events.append("account.sessions_revoked", user_id=user_id)

    def set_academic(self, user_id: str, granted: bool) -> None:
        """For the operator only: admits an academic account that is not
        recognised through the institution's sign-in, or withdraws that."""
        with self._write_lock:
            if self.get_by_id(user_id) is None:
                raise AccountsError("No such account.")
            self.events.append("account.academic_set", user_id=user_id, granted=bool(granted))

    def set_role(self, user_id: str, role: str) -> None:
        """The person's own choice of role. A presentation preference only: it changes no permission."""
        from dhra.roles import ROLES
        if role not in ROLES:
            raise AccountsError("Unknown role.")
        with self._write_lock:
            account = self.get_by_id(user_id)
            if account is None:
                raise AccountsError("No such account.")
            if account.role != role:
                self.events.append("account.role_set", user_id=user_id, role=role)

    def operator_unlink(self, user_id: str, provider: str) -> None:
        """For the operator only: removes a sign-in connection, including a
        membership-checking one that the holder can not remove."""
        with self._write_lock:
            account = self.get_by_id(user_id)
            if account is None or not any(i[0] == provider for i in account.identities):
                raise AccountsError("That sign-in is not connected.")
            self.events.append("account.identity_unlinked", user_id=user_id, provider=provider)

    def end_session(self, user_id: str, session_id: str, expires: float) -> None:
        """Logout. Written down so that a restart of the server does not make
        the signed cookie, which is valid by itself, work again."""
        with self._write_lock:
            # once is enough: a signed cookie sent again and again must not grow the log
            if self.get_by_id(user_id) is not None and not self.session_ended(user_id, session_id):
                self.events.append("account.session_ended", user_id=user_id, session_id=session_id, expires=expires)

    def session_ended(self, user_id: str, session_id: str) -> bool:
        now = time.time()
        return any(
            e["type"] == "account.session_ended" and e["user_id"] == user_id and e["session_id"] == session_id
            and e["expires"] > now
            for e in self._log()
        )

    def _fold(self) -> tuple[dict[str, Account], dict[str, Account]]:
        by_id: dict[str, Account] = {}
        for event in self._log():
            kind, user_id = event["type"], event["user_id"]
            if kind == "account.created":
                identity = event.get("identity")
                by_id[user_id] = Account(
                    user_id=user_id,
                    username=event["username"],
                    password_hash=event["password_hash"],
                    created_at=datetime.fromisoformat(event["created_at"]),
                    email=event.get("email"),
                    identities=frozenset({tuple(identity)}) if identity else frozenset(),
                )
            elif kind == "account.erased":
                by_id.pop(user_id, None)
            elif user_id in by_id:
                account = by_id[user_id]
                if kind == "account.password_set":
                    by_id[user_id] = replace(
                        account, password_hash=event["password_hash"],
                        sessions_valid_from=datetime.fromisoformat(event["ts"]).timestamp(),
                    )
                elif kind == "account.identity_linked":
                    by_id[user_id] = replace(account, identities=account.identities | {(event["provider"], event["subject"])})
                elif kind == "account.academic_set":
                    by_id[user_id] = replace(account, academic=bool(event["granted"]))
                elif kind == "account.role_set":
                    by_id[user_id] = replace(account, role=event["role"])
                elif kind == "account.sessions_revoked":
                    by_id[user_id] = replace(account, sessions_valid_from=datetime.fromisoformat(event["ts"]).timestamp())
                elif kind == "account.identity_unlinked":
                    # whoever signed in through the removed method must not stay signed in
                    by_id[user_id] = replace(
                        account, identities=frozenset(i for i in account.identities if i[0] != event["provider"]),
                        sessions_valid_from=datetime.fromisoformat(event["ts"]).timestamp(),
                    )
        return by_id, {a.username.lower(): a for a in by_id.values()}

    def get_by_username(self, username: str) -> Account | None:
        _by_id, by_username = self._fold()
        return by_username.get(username.lower())

    def accounts(self) -> list[Account]:
        """Every existing account, oldest first (for the operator's view)."""
        return sorted(self._fold()[0].values(), key=lambda a: a.created_at)

    def get_by_id(self, user_id: str) -> Account | None:
        by_id, _by_username = self._fold()
        return by_id.get(user_id)

    def get_by_email(self, email: str) -> Account | None:
        wanted = normalise_email(email)
        if wanted is None:
            return None
        return next((a for a in self._fold()[0].values() if a.email == wanted), None)

    def get_by_identity(self, provider: str, subject: str) -> Account | None:
        return next((a for a in self._fold()[0].values() if (provider, subject) in a.identities), None)

    def user_store_path(self, user_id: str) -> Path:
        return self.users_dir / user_id / "store"

    def _create(self, username: str, password_hash: str, *, email: str | None = None,
                identity: tuple[str, str] | None = None) -> Account:
        user_id = new_ulid()
        created_at = datetime.now(timezone.utc)
        self.events.append(
            "account.created",
            user_id=user_id,
            username=username,
            password_hash=password_hash,
            created_at=created_at.isoformat(),
            email=email,
            identity=list(identity) if identity else None,
        )
        self.user_store_path(user_id).mkdir(parents=True, exist_ok=True)
        return Account(user_id=user_id, username=username, password_hash="", created_at=created_at, email=email,
                       identities=frozenset({identity}) if identity else frozenset())

    def create_account(self, username: str, password: str) -> Account:
        """An account known by a freely chosen user name."""
        username = username.strip()
        if not username:
            raise AccountsError("Username is required.")
        if len(username) > _MAX_USERNAME or not username.isprintable():
            raise AccountsError(f"Username must be at most {_MAX_USERNAME} visible characters.")
        check_password(password)
        password_hash = hash_password(password)
        with self._write_lock:
            if self.get_by_username(username) is not None:
                raise AccountsError("That username is already taken.")
            return self._create(username, password_hash)

    def _free_username(self, wanted: str) -> str:
        name = wanted
        while self.get_by_username(name) is not None:
            name = f"{wanted}-{secrets.token_hex(2)}"
        return name

    def create_email_account(self, email: str, password: str) -> Account:
        """Only call after the person proved they receive mail at `email`."""
        address = normalise_email(email)
        if address is None:
            raise AccountsError("That is not a valid email address.")
        check_password(password)
        password_hash = hash_password(password)
        with self._write_lock:
            if self.get_by_email(address) is not None:
                raise AccountsError("An account for this address already exists.")
            return self._create(self._free_username(address), password_hash, email=address)

    def create_external_account(self, provider: str, subject: str, email: str | None) -> Account:
        """`email` must be one the provider says it verified, else None."""
        address = normalise_email(email) if email else None
        with self._write_lock:
            existing = self.get_by_identity(provider, subject)
            if existing is not None:
                return existing
            if address is not None and self.get_by_email(address) is not None:
                # never joined automatically: the owner signs in the old way and connects the provider themselves
                raise AccountsError("An account for this address already exists.")
            wanted = address or f"{provider}-{secrets.token_hex(4)}"
            return self._create(self._free_username(wanted), "", email=address, identity=(provider, subject))

    def link_identity(self, user_id: str, provider: str, subject: str) -> None:
        with self._write_lock:
            owner = self.get_by_identity(provider, subject)
            if owner is not None and owner.user_id != user_id:
                raise AccountsError("That sign-in is already connected to another account.")
            if self.get_by_id(user_id) is None:
                raise AccountsError("No such account.")
            if owner is None:
                self.events.append("account.identity_linked", user_id=user_id, provider=provider, subject=subject)

    def unlink_provider(self, user_id: str, provider: str, *, can_mail_reset_link: bool) -> None:
        """Disconnects every sign-in of one provider and ends all sessions.
        Refused if the account would be left with no way in."""
        with self._write_lock:
            account = self.get_by_id(user_id)
            if account is None or not any(i[0] == provider for i in account.identities):
                raise AccountsError("That sign-in is not connected.")
            others = any(i[0] != provider for i in account.identities)
            if not (account.password_hash or others or (account.email and can_mail_reset_link)):
                raise AccountsError("This is the only way into your account; connect another one first.")
            self.events.append("account.identity_unlinked", user_id=user_id, provider=provider)

    def set_password(self, user_id: str, password: str) -> None:
        check_password(password)
        password_hash = hash_password(password)
        with self._write_lock:
            if self.get_by_id(user_id) is None:
                raise AccountsError("No such account.")
            self.events.append("account.password_set", user_id=user_id, password_hash=password_hash)

    def erase(self, user_id: str) -> bool:
        """Deletes the account and everything in its workspace for good: the
        registry entries (name, address, password hash, sign-in links) and
        the whole store directory. Only a record that an id was erased
        stays. False if there is no such account."""
        with self._write_lock:
            if self.get_by_id(user_id) is None:
                return False
            # the files first: if this fails, the account still exists and deleting can be tried again
            directory = self.users_dir / user_id
            if directory.exists():
                shutil.rmtree(directory)
            self.events.erase(
                lambda events: {e["seq"] for e in events if e["user_id"] == user_id}, "account.erased", user_id=user_id
            )
            if directory.exists():  # a request that was already running may have recreated it in between
                shutil.rmtree(directory, ignore_errors=True)
            return True

    def find_login(self, login: str) -> Account | None:
        """The account behind an email address or user name. Reads the
        registry exactly once whatever the answer, so the time taken does not
        tell whether an account exists."""
        by_id, by_username = self._fold()
        address = normalise_email(login)
        by_address = next((a for a in by_id.values() if address is not None and a.email == address), None)
        return by_address or by_username.get(login.strip().lower())

    def authenticate(self, login: str, password: str) -> Account:
        """`login` is an email address or a user name."""
        account = self.find_login(login)
        if len(password) > _MAX_PASSWORD:
            password, account = "", None
        usable = account is not None and bool(account.password_hash)
        # An unknown name costs the same hashing work as a wrong password: the answer time must not tell which
        # accounts exist.
        ok = verify_password(password, account.password_hash if usable else _DUMMY_HASH)
        if not usable or not ok:
            raise AccountsError("Incorrect username or password.")
        return account
