"""Shared project workspaces on a multi-user installation: one DHRA store that
several accounts work in, with a role each.

  owner   everything, including members, erasing sources and closing the project
  editor  adds, reads, corrects, assesses
  reader  looks

Membership is a small separate file, not an append-only log: removing a person
or a project must really remove it. One server process only (as the store).
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROLES = ("owner", "editor", "reader")
MAX_OWNED = 3  # each project has its own storage allowance
MAX_MEMBERS = 50
_ID_RE = re.compile(r"^[0-9a-f]{16}$")


class ProjectError(Exception):
    """User-facing: a translation key."""


@dataclass(frozen=True)
class Project:
    project_id: str
    name: str
    members: dict[str, str]  # user id -> role
    created: str


class ProjectStore:
    def __init__(self, accounts_dir: Path):
        self.root = Path(accounts_dir) / "projects"
        self.path = Path(accounts_dir) / "projects.json"
        self._lock = threading.RLock()

    def _read(self) -> dict[str, dict]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, project_id: str) -> Project | None:
        row = self._read().get(project_id)
        return None if row is None else Project(project_id, row["name"], dict(row["members"]), row["created"])

    def role(self, project_id: str, user_id: str) -> str | None:
        project = self.get(project_id) if _ID_RE.match(project_id) else None
        return None if project is None else project.members.get(user_id)

    def of(self, user_id: str) -> list[Project]:
        return sorted((Project(i, r["name"], dict(r["members"]), r["created"]) for i, r in self._read().items()
                       if user_id in r["members"]), key=lambda p: p.name.lower())

    def store_path(self, project_id: str) -> Path:
        if not _ID_RE.match(project_id):
            raise ProjectError("projects.unknown")
        return self.root / project_id / "store"

    def create(self, name: str, owner: str) -> str:
        name = " ".join(name.split())
        if not name or len(name) > 120:
            raise ProjectError("projects.bad_name")
        with self._lock:
            data = self._read()
            if sum(r["members"].get(owner) == "owner" for r in data.values()) >= MAX_OWNED:
                raise ProjectError("projects.too_many")
            project_id = secrets.token_hex(8)
            self.store_path(project_id).mkdir(parents=True)
            data[project_id] = {"name": name, "members": {owner: "owner"}, "created": datetime.now(timezone.utc).isoformat()}
            self._write(data)
        return project_id

    def set_member(self, project_id: str, user_id: str, role: str | None) -> None:
        """`role=None` removes. A project never loses its last owner."""
        if role is not None and role not in ROLES:
            raise ProjectError("projects.unknown")
        with self._lock:
            data = self._read()
            if project_id not in data:
                raise ProjectError("projects.unknown")
            members = dict(data[project_id]["members"])
            if role is None:
                members.pop(user_id, None)
            else:
                members[user_id] = role
            if "owner" not in members.values():
                raise ProjectError("projects.last_owner")
            if len(members) > MAX_MEMBERS:
                raise ProjectError("projects.too_many_members")
            data[project_id]["members"] = members
            self._write(data)

    def close(self, project_id: str) -> None:
        """Deletes the project and everything in it."""
        with self._lock:
            data = self._read()
            if data.pop(project_id, None) is None:
                return
            self._write(data)
            shutil.rmtree(self.root / project_id, ignore_errors=True)

    def forget_user(self, user_id: str) -> None:
        """An account is being deleted: leave every project; hand ownership to
        the longest-standing member, or delete a project nobody else is in."""
        with self._lock:
            for project in self.of(user_id):
                others = {u: r for u, r in project.members.items() if u != user_id}
                if not others:
                    self.close(project.project_id)
                    continue
                if "owner" not in others.values():
                    heir = next((u for u, r in others.items() if r == "editor"), next(iter(others)))
                    others[heir] = "owner"
                data = self._read()
                data[project.project_id]["members"] = others
                self._write(data)
