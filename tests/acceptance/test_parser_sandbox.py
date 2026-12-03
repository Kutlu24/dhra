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


def test_nothing_left_behind_can_point_elsewhere(tmp_path):
    from dhra.transcribe import read_output

    secret, work = tmp_path / "accounts.jsonl", tmp_path / "work"
    secret.write_text("SECRET")
    work.mkdir()
    for command in (["ln", "-s", str(secret), str(work / "out.txt")], ["mkfifo", str(work / "pipe")],
                    ["ln", str(secret), str(work / "hard")]):
        assert run(command, write=(str(work),)).returncode != 0, command
    assert not list(work.iterdir())
    (work / "link").symlink_to(secret)  # and were one there anyway, it is not followed
    with pytest.raises(OSError):
        read_output(work / "link")


def test_no_datagram_or_local_sockets_either():
    interpreter = (str(__import__("pathlib").Path(sys.base_prefix)),)
    for family, kind in (("AF_INET", "SOCK_DGRAM"), ("AF_UNIX", "SOCK_STREAM"), ("AF_INET6", "SOCK_STREAM")):
        result = run([sys.executable, "-I", "-c", f"import socket; socket.socket(socket.{family}, socket.{kind})"], read=interpreter)
        assert result.returncode != 0 and "PermissionError" in result.stderr, family


def test_required_means_complete(monkeypatch):
    monkeypatch.setenv("DHRA_PARSER_SANDBOX", "required")
    monkeypatch.setattr(sandbox, "abi", lambda: sandbox.FULL_ABI - 1)
    with pytest.raises(OSError):
        limited(["cat"])


def test_modes(monkeypatch):
    monkeypatch.setenv("DHRA_PARSER_SANDBOX", "off")
    assert sandbox.__file__ not in limited(["cat"])
    monkeypatch.setenv("DHRA_PARSER_SANDBOX", "required")
    monkeypatch.setattr(sandbox, "abi", lambda: 0)
    with pytest.raises(OSError):
        limited(["cat"])
