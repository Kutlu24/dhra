"""A parser of untrusted files reaches only what it was handed."""

import subprocess
import sys

import pytest

from dhra import sandbox
from dhra.transcribe import limited

pytestmark = pytest.mark.skipif(sandbox.abi() < 1, reason="kernel without Landlock")


def run(command, **kw):
    return subprocess.run(limited(command, **kw), capture_output=True, text=True, timeout=60)


def test_only_the_handed_paths_are_readable_and_writable(tmp_path):
    secret, work = tmp_path / "accounts.jsonl", tmp_path / "work"
    secret.write_text("SECRET")
    work.mkdir()
    (work / "in").write_text("input")
    assert run(["cat", str(work / "in")], write=(str(work),)).stdout == "input"
    denied = run(["cat", str(secret)], write=(str(work),))
    assert denied.returncode != 0 and "SECRET" not in denied.stdout
    assert run(["cat", "/etc/passwd"]).returncode != 0
    assert run(["cp", str(work / "in"), str(work / "out")], write=(str(work),)).returncode == 0
    assert run(["cp", str(work / "in"), str(tmp_path / "escaped")], write=(str(work),)).returncode != 0
    assert not (tmp_path / "escaped").exists()
    assert run(["cat", str(secret)], read=(str(secret),)).stdout == "SECRET"


@pytest.mark.skipif(sandbox.abi() < 4, reason="kernel without Landlock network rules")
def test_no_connections(tmp_path):
    import socket

    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    code = f"import socket; socket.create_connection(('127.0.0.1', {port}), 2)"
    interpreter = (str(__import__("pathlib").Path(sys.base_prefix)),)
    result = run([sys.executable, "-I", "-c", code], read=interpreter)
    server.close()
    assert result.returncode != 0 and "PermissionError" in result.stderr


def test_modes(monkeypatch):
    monkeypatch.setenv("DHRA_PARSER_SANDBOX", "off")
    assert sandbox.__file__ not in limited(["cat"])
    monkeypatch.setenv("DHRA_PARSER_SANDBOX", "required")
    monkeypatch.setattr(sandbox, "abi", lambda: 0)
    with pytest.raises(OSError):
        limited(["cat"])
