"""A person's own model connections (API keys), stored encrypted.

Deliberately *not* in the event log: the log is append-only and exported, and a
key must be neither. One small file per store, mode 600, removed with the
account's directory. The key is encrypted with a secret the file does not
contain, so a copied data directory or backup alone does not reveal it. Whoever
runs the server and holds that secret can decrypt it -- the web page says so.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import threading
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from dhra.llm import LLMClient, LLMConfig, LLMError
from dhra.ocr import (DEFAULT_ANTHROPIC_MODEL, DEFAULT_GEMINI_MODEL, GEMINI_BASE_URL, AnthropicEngine, Engine, OCRError,
                      OpenAIVisionEngine, _FALLBACK_MODELS, _PublicOnlySession, check_endpoint)

FILE_NAME = "connections.json"
MAX_CONNECTIONS = 10
_lock = threading.Lock()


@dataclass(frozen=True)
class Connection:
    id: str
    label: str
    kind: str  # "anthropic" | "gemini" | "openai"
    model: str
    base_url: str


def local_secret(data_root: Path, key_dir: Path | None = None) -> str:
    """For single-user installations without a configured secret. The key file
    lives in the person's configuration directory ($DHRA_KEY_DIR, default
    ~/.config/dhra), never inside the data it protects: a copy or backup of the
    store must not carry both. A multi-user server gets no such fallback."""
    directory = Path(key_dir or os.environ.get("DHRA_KEY_DIR") or Path.home() / ".config" / "dhra").resolve()
    if directory.is_relative_to(Path(data_root).resolve()):
        raise OCRError("DHRA_KEY_DIR must lie outside the data directory.")
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / "connections.key"
    with _lock:
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return path.read_text().strip()
        value = secrets.token_urlsafe(32)
        with os.fdopen(fd, "w") as handle:
            handle.write(value)
        return value


MIN_MASTER_KEY = 32


def master_key(data_root: Path | None, environ: dict[str, str] | None = None) -> str | None:
    """The server's key for stored API keys: DHRA_CONNECTIONS_KEY_FILE (a file
    outside the data directory) or DHRA_CONNECTIONS_KEY. None: not set up, and
    a server with accounts then keeps no keys. A broken setting is an error."""
    env = os.environ if environ is None else environ
    file = (env.get("DHRA_CONNECTIONS_KEY_FILE") or "").strip()
    if file:
        path = Path(file).resolve()
        if data_root is not None and path.is_relative_to(Path(data_root).resolve()):
            raise ValueError("DHRA_CONNECTIONS_KEY_FILE must lie outside the data directory.")
        try:
            value = path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ValueError(f"DHRA_CONNECTIONS_KEY_FILE can not be read: {exc}") from exc
    else:
        value = (env.get("DHRA_CONNECTIONS_KEY") or "").strip()
        if not value:
            return None
    if len(value) < MIN_MASTER_KEY:
        raise ValueError(f"The connections master key needs at least {MIN_MASTER_KEY} characters.")
    return value


def previous_master_key(environ: dict[str, str] | None = None) -> str | None:
    """A temporary decryption key during planned rotation; remove after all stores are rewrapped."""
    env = os.environ if environ is None else environ
    value = (env.get("DHRA_CONNECTIONS_KEY_PREVIOUS") or "").strip()
    if value and len(value) < MIN_MASTER_KEY:
        raise ValueError(f"The previous connections key needs at least {MIN_MASTER_KEY} characters.")
    return value or None


def check_byok_policy(kind: str, base_url: str, environ: dict[str, str] | None = None) -> None:
    """Apply the operator's policy at creation and every use of a stored key."""
    env = os.environ if environ is None else environ
    policy = env.get("DHRA_BYOK_POLICY", "allow").strip().lower()
    if policy not in ("allow", "disabled"):
        raise OCRError("DHRA_BYOK_POLICY must be allow or disabled.")
    if policy == "disabled":
        raise OCRError("Personal model connections are disabled on this installation.")
    hosts = {host.strip().lower() for host in env.get("DHRA_BYOK_ALLOWED_HOSTS", "").split(",") if host.strip()}
    endpoint = {"anthropic": "api.anthropic.com", "gemini": urlsplit(GEMINI_BASE_URL).hostname}.get(kind,
                                                                                                      urlsplit(base_url).hostname)
    if hosts and endpoint not in hosts:
        raise OCRError("This model endpoint is not allowed by the installation policy.")


def _fernet(secret: str) -> Fernet:
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b"dhra-connections\0" + secret.encode("utf-8")).digest()))


class AnthropicLLMClient(LLMClient):
    """A person's own Claude key, for the same text calls as every other model."""

    def __init__(self, api_key: str, config: LLMConfig, *, client: object | None = None):
        super().__init__(config)
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key, base_url="https://api.anthropic.com", timeout=config.timeout)
        self._anthropic = client

    def complete(self, messages: list[dict], *, temperature: float = 0.0, max_tokens: int = 1024) -> str:
        import anthropic

        # no temperature: current Claude models do not accept it
        request = dict(model=self.config.model, max_tokens=max(max_tokens, 4096),
                       messages=[m for m in messages if m["role"] != "system"])
        if system := "\n\n".join(m["content"] for m in messages if m["role"] == "system"):
            request["system"] = system
        try:
            if self.config.model in _FALLBACK_MODELS:
                stream = self._anthropic.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **request)
            else:
                stream = self._anthropic.messages.stream(**request)
            with stream as active:
                message = active.get_final_message()
        except anthropic.APIStatusError as exc:
            raise LLMError(f"The Claude API refused the request (HTTP {exc.status_code}).") from exc
        except anthropic.APIError as exc:
            raise LLMError("The Claude API could not be reached.") from exc
        text = "".join(block.text for block in message.content if block.type == "text").strip()
        if not text or message.stop_reason == "refusal":
            raise LLMError("The Claude API returned no answer.")
        return text


class ConnectionStore:
    def __init__(self, root: Path, secret: str, old_secrets: tuple[str, ...] = ()):
        """`old_secrets`: earlier keys (the session secret, used before the
        separate master key existed); what they encrypted is re-encrypted on use."""
        self.path = Path(root) / FILE_NAME
        self._fernet = _fernet(secret)
        self._any = MultiFernet([self._fernet, *(_fernet(s) for s in old_secrets if s and s != secret)])

    def _read(self) -> list[dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        return data if isinstance(data, list) else []

    def _write(self, rows: list[dict]) -> None:
        tmp = self.path.with_name(self.path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(rows, handle, ensure_ascii=False)
        os.replace(tmp, self.path)

    def list(self) -> list[Connection]:
        return [Connection(r["id"], r["label"], r["kind"], r["model"], r.get("base_url", "")) for r in self._read()]

    def add(self, *, label: str, kind: str, api_key: str, model: str = "", base_url: str = "") -> str:
        label, model, base_url, api_key = label.strip(), model.strip(), base_url.strip(), api_key.strip()
        if kind not in ("anthropic", "gemini", "openai"):
            raise OCRError("Unknown kind of connection.")
        check_byok_policy(kind, base_url)
        if kind == "anthropic":
            model, base_url = model or DEFAULT_ANTHROPIC_MODEL, ""
        elif kind == "gemini":
            model, base_url = model or DEFAULT_GEMINI_MODEL, ""
        else:
            if not model:
                raise OCRError("Give the model's name.")
            check_endpoint(base_url)
        if not label or not api_key:
            raise OCRError("Give a name and an API key.")
        if len(label) > 80 or len(model) > 200 or len(base_url) > 500 or len(api_key) > 500:
            raise OCRError("One of the fields is too long.")
        if not (api_key.isascii() and api_key.isprintable()):
            raise OCRError("This does not look like an API key.")
        with _lock:
            rows = self._read()
            if len(rows) >= MAX_CONNECTIONS:
                raise OCRError(f"At most {MAX_CONNECTIONS} connections.")
            connection_id = secrets.token_hex(8)
            rows.append({"id": connection_id, "label": label, "kind": kind, "model": model, "base_url": base_url,
                         "key": self._fernet.encrypt(api_key.encode()).decode()})
            self._write(rows)
        return connection_id

    def remove(self, connection_id: str) -> None:
        with _lock:
            self._write([r for r in self._read() if r["id"] != connection_id])

    def rotate_all(self) -> int:
        """Rewrap every stored key with the current master key, or change nothing.

        Run while the web server is stopped. A failed old key never causes a
        partial rewrite of this store. The caller can then remove the old key.
        """
        with _lock:
            rows = self._read()
            replacements: list[tuple[dict, str]] = []
            for row in rows:
                try:
                    token = row["key"].encode()
                    self._any.decrypt(token)  # validate every row before replacing the file
                    self._fernet.decrypt(token)
                except InvalidToken:
                    try:
                        replacements.append((row, self._any.rotate(token).decode()))
                    except InvalidToken as exc:
                        raise OCRError("A stored key cannot be decrypted; rotation stopped.") from exc
            if replacements:
                for row, token in replacements:
                    row["key"] = token
                self._write(rows)
            return len(replacements)

    def _row_and_key(self, connection_id: str) -> tuple[dict, str]:
        row = next((r for r in self._read() if r["id"] == connection_id), None)
        if row is None:
            raise OCRError("No such connection.")
        token = row["key"].encode()
        try:
            key = self._any.decrypt(token).decode()
        except InvalidToken as exc:
            raise OCRError("The stored key can no longer be decrypted; delete the connection and add it again.") from exc
        try:
            self._fernet.decrypt(token)
        except InvalidToken:
            with _lock:
                rows = self._read()
                for other in rows:
                    if other["id"] == connection_id:
                        other["key"] = self._fernet.encrypt(key.encode()).decode()
                self._write(rows)
        return row, key

    def engine(self, connection_id: str) -> Engine:
        row, key = self._row_and_key(connection_id)
        check_byok_policy(row["kind"], row.get("base_url", ""))
        if row["kind"] == "anthropic":
            return AnthropicEngine(key, row["model"])
        if row["kind"] == "gemini":
            return OpenAIVisionEngine(GEMINI_BASE_URL, key, row["model"], public_only=True, label="gemini")
        return OpenAIVisionEngine(row["base_url"], key, row["model"], public_only=True, label="user")

    def llm_client(self, connection_id: str, profile_id: str) -> LLMClient:
        row, key = self._row_and_key(connection_id)
        check_byok_policy(row["kind"], row.get("base_url", ""))
        base_url = {"anthropic": "https://api.anthropic.com", "gemini": GEMINI_BASE_URL}.get(row["kind"], row["base_url"]).rstrip("/")
        config = LLMConfig(base_url, key, row["model"], 300.0, profile=profile_id, location="external")
        if row["kind"] == "anthropic":
            return AnthropicLLMClient(key, config)
        check_endpoint(base_url, resolve=False)
        return LLMClient(config, session=_PublicOnlySession())  # type: ignore[arg-type]
