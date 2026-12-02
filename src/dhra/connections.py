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

from cryptography.fernet import Fernet, InvalidToken

from dhra.ocr import DEFAULT_ANTHROPIC_MODEL, DEFAULT_GEMINI_MODEL, GEMINI_BASE_URL, AnthropicEngine, Engine, OCRError, OpenAIVisionEngine, check_endpoint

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


class ConnectionStore:
    def __init__(self, root: Path, secret: str):
        self.path = Path(root) / FILE_NAME
        digest = hashlib.sha256(b"dhra-connections\0" + secret.encode("utf-8")).digest()
        self._fernet = Fernet(base64.urlsafe_b64encode(digest))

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

    def engine(self, connection_id: str) -> Engine:
        row = next((r for r in self._read() if r["id"] == connection_id), None)
        if row is None:
            raise OCRError("No such connection.")
        try:
            key = self._fernet.decrypt(row["key"].encode()).decode()
        except InvalidToken as exc:
            raise OCRError("The stored key can no longer be decrypted; delete the connection and add it again.") from exc
        if row["kind"] == "anthropic":
            return AnthropicEngine(key, row["model"])
        if row["kind"] == "gemini":
            return OpenAIVisionEngine(GEMINI_BASE_URL, key, row["model"], public_only=True, label="gemini")
        return OpenAIVisionEngine(row["base_url"], key, row["model"], public_only=True, label="user")
