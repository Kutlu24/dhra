"""Filesystem and network confinement for the programs that parse untrusted
files, using Linux Landlock (unprivileged, also inside a container).

Run as a launcher: `python -I sandbox.py [--read P]... [--write DIR]... -- cmd`.
The command can then read the system's programs and libraries and the paths
named, create only plain files in the directories named, and open no socket. Other
users' stores, the accounts file and keys are out of its reach even if a
crafted document takes the parser over. Standard library only: it is started
as a plain script.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import sys

_CREATE, _ADD, _RESTRICT = 444, 445, 446  # the same numbers on x86_64 and arm64
_EXECUTE, _WRITE_FILE, _READ_FILE, _READ_DIR = 1, 2, 4, 8
_REMOVE_DIR, _REMOVE_FILE, _MAKE_DIR, _MAKE_REG = 1 << 4, 1 << 5, 1 << 7, 1 << 8
_TRUNCATE, _IOCTL_DEV, _REFER = 1 << 14, 1 << 15, 1 << 13
# what a parser may do in its working directory: plain files and folders. No symbolic links, sockets, pipes or
# device nodes, and no linking or moving across directories: the application reads what is left there.
_WRITE = _READ_FILE | _READ_DIR | _WRITE_FILE | _REMOVE_DIR | _REMOVE_FILE | _MAKE_DIR | _MAKE_REG | _TRUNCATE
FULL_ABI = 6  # truncation (3), TCP (4) and signal/abstract-socket scoping (6) are all restricted from here on
_FILE_RIGHTS = _EXECUTE | _WRITE_FILE | _READ_FILE | _TRUNCATE | _IOCTL_DEV
_READ = _EXECUTE | _READ_FILE | _READ_DIR
SYSTEM_PATHS = ("/usr", "/lib", "/lib64", "/bin", "/sbin", "/etc/ld.so.cache", "/etc/fonts", "/var/cache/fontconfig",
                "/dev/urandom", "/proc/self", "/proc/cpuinfo", "/proc/meminfo", "/sys/devices/system/cpu")


class _Ruleset(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64), ("handled_access_net", ctypes.c_uint64), ("scoped", ctypes.c_uint64)]


class _PathBeneath(ctypes.Structure):
    _pack_ = 1
    _layout_ = "ms"  # packed as the kernel defines it
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def _libc():
    return ctypes.CDLL(None, use_errno=True)


def abi() -> int:
    """The kernel's Landlock version; 0 where there is none."""
    if sys.platform != "linux" or os.uname().machine not in ("x86_64", "aarch64"):
        return 0
    return max(0, _libc().syscall(_CREATE, None, ctypes.c_size_t(0), ctypes.c_uint32(1)))


def _check(result: int, what: str) -> int:
    if result < 0:
        raise OSError(ctypes.get_errno(), f"landlock: {what} failed")
    return result


class _Filter(ctypes.Structure):
    _fields_ = [("code", ctypes.c_uint16), ("jt", ctypes.c_uint8), ("jf", ctypes.c_uint8), ("k", ctypes.c_uint32)]


class _Program(ctypes.Structure):
    _fields_ = [("len", ctypes.c_uint16), ("filter", ctypes.POINTER(_Filter))]


def _no_sockets(libc) -> None:
    """A seccomp filter: no socket of any family (TCP, UDP, local) and no io_uring, which could make one."""
    arch, socket_call = {"x86_64": (0xC000003E, 41), "aarch64": (0xC00000B7, 198)}[os.uname().machine]
    load, equal, at_least, ret = 0x20, 0x15, 0x35, 0x06
    code = (_Filter * 8)(
        _Filter(load, 0, 0, 4), _Filter(equal, 0, 5, arch), _Filter(load, 0, 0, 0), _Filter(at_least, 3, 0, 0x40000000),
        _Filter(equal, 2, 0, socket_call), _Filter(equal, 1, 0, 425), _Filter(ret, 0, 0, 0x7FFF0000),
        _Filter(ret, 0, 0, 0x00050001))  # EPERM
    program = _Program(len(code), code)
    _check(libc.prctl(22, 2, ctypes.byref(program), 0, 0), "seccomp")


def confine(read: list[str], write: list[str]) -> None:
    """Restricts the calling process, for good."""
    version, libc = abi(), _libc()
    if version < 1:
        raise OSError("landlock is not available")
    every = (1 << 13) - 1
    every |= (_REFER if version >= 2 else 0) | (_TRUNCATE if version >= 3 else 0) | (_IOCTL_DEV if version >= 5 else 0)
    attr = _Ruleset(every, 3 if version >= 4 else 0, 3 if version >= 6 else 0)  # net: no TCP at all
    size = 8 if version < 4 else 16 if version < 6 else 24
    ruleset = _check(libc.syscall(_CREATE, ctypes.byref(attr), ctypes.c_size_t(size), ctypes.c_uint32(0)), "create")

    def allow(path: str, rights: int) -> None:
        try:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        except FileNotFoundError:
            return
        try:
            if not os.path.isdir(path):
                rights &= _FILE_RIGHTS
            rule = _PathBeneath(rights & every, fd)
            _check(libc.syscall(_ADD, ruleset, ctypes.c_int(1), ctypes.byref(rule), ctypes.c_uint32(0)), f"rule {path}")
        finally:
            os.close(fd)

    for path in (*SYSTEM_PATHS, *read):
        allow(path, _READ)
    allow("/dev/null", _READ_FILE | _WRITE_FILE | _TRUNCATE)
    for path in write:
        allow(path, _WRITE)
    _check(libc.prctl(38, 1, 0, 0, 0), "no_new_privs")
    _check(libc.syscall(_RESTRICT, ruleset, ctypes.c_uint32(0)), "restrict")
    os.close(ruleset)
    _no_sockets(libc)


def _installation(program: str) -> list[str]:
    """For a program installed outside the system directories: its own prefix."""
    path = shutil.which(program) or program
    real = os.path.realpath(path)
    if real.startswith(("/usr/", "/bin/", "/sbin/", "/lib/")):
        return []
    directory = os.path.dirname(real)
    prefix = os.path.dirname(directory)
    wide = prefix in ("/", "/home", os.path.expanduser("~"))
    return [directory if wide or os.path.basename(directory) != "bin" else prefix]


def main(argv: list[str]) -> None:
    read: list[str] = []
    write: list[str] = []
    while argv and argv[0] != "--":
        flag, value, argv = argv[0], argv[1], argv[2:]
        {"--read": read, "--write": write}[flag].append(value)
    command = argv[1:]
    if os.environ.get("TESSDATA_PREFIX"):
        read.append(os.environ["TESSDATA_PREFIX"])
    if write:
        os.environ["TMPDIR"] = write[0]
    try:
        confine(read + _installation(command[0]), write)
    except OSError as exc:
        print(f"sandbox: {exc}", file=sys.stderr)
        raise SystemExit(126) from exc
    os.execvp(command[0], command)


if __name__ == "__main__":
    main(sys.argv[1:])
