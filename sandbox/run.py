"""OS-level Python code-execution sandbox for untrusted code (Contract X1).

Uses macOS ``/usr/bin/sandbox-exec`` (Seatbelt default-deny profile with
``(deny network*)``, ``(deny process-fork)``, ``(deny file-write-flags)``,
and restricted ``process-exec`` / ``signal`` / filesystem rules),
``resource.setrlimit``, isolated Python mode (``-I``), process-group isolation
with ``WNOWAIT``-guarded reaping, bounded thread-safe stream draining,
``dir_fd``-based symlink-safe file collection and cleanup, and a parent-side
RSS memory watchdog.

Pure Python standard library only.
"""

from __future__ import annotations

import errno
import fnmatch
import json
import math
import os
import resource
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

__all__ = ["Result", "SandboxUnavailable", "run_python", "self_test"]

# Constants from Contract X1
_SANDBOX_EXEC = "/usr/bin/sandbox-exec"
_PS_BIN = "/bin/ps"
_ENTRY_FILENAME = "_sandbox_entry.py"

_MAX_STREAM_BYTES = 64 * 1024              # 64 KiB per stream (stdout / stderr)
_MAX_FSIZE_BYTES = 8 * 1024 * 1024         # 8 MiB file-size rlimit
_MAX_NOFILE = 64                           # 64 open file descriptors rlimit
_NPROC_HEADROOM = 16                       # defense-in-depth RLIMIT_NPROC headroom
_MAX_RSS_KIB = 1024 * 1024                 # 1 GiB resident memory watchdog limit (KiB)
_MAX_DISK_BYTES = 256 * 1024 * 1024        # 256 MiB total work-dir disk watchdog limit
_MAX_DISK_SCAN_DEPTH = 512                 # fail-closed nesting depth cap for disk watchdog
_MAX_DISK_SCAN_ENTRIES = 50_000            # fail-closed entry count cap for disk watchdog
_MAX_COLLECT_FILE_BYTES = 4 * 1024 * 1024  # 4 MiB per collected file
_MAX_COLLECT_FILES = 8                     # at most 8 collected files
_MAX_WALK_DEPTH = 32                       # directory traversal depth cap for collect
_MAX_WALK_ENTRIES = 10_000                 # directory traversal entry cap for collect
_MAX_CPU_RLIMIT_S = 86_400                 # clamp RLIMIT_CPU to avoid int/rlimit overflow
_DISK_POLL_S = 0.01                        # 10 ms disk watchdog poll cadence
_RSS_POLL_S = 0.05                         # 50 ms RSS watchdog poll cadence
_READ_CHUNK_BYTES = 8192

_REPO_ROOT = Path(__file__).resolve().parent.parent
_VENV_DIR = _REPO_ROOT / ".venv"
_VENV_PYTHON = _VENV_DIR / "bin" / "python"

# macOS CoreFoundation injects __CF_USER_TEXT_ENCODING during dyld/framework init
_ALLOWED_BASE_ENV_KEYS = frozenset(
    {"PATH", "HOME", "TMPDIR", "LANG", "__CF_USER_TEXT_ENCODING"}
)
_DISALLOWED_PY_BASE_ROOTS = frozenset({"/", "/usr", "/usr/local", "/opt/homebrew", "/opt"})

_self_test_lock = threading.Lock()
_spawn_lock = threading.Lock()
_self_test_passed = False


class SandboxUnavailable(RuntimeError):
    """Raised when required sandbox isolation cannot be demonstrated."""


@dataclass(frozen=True)
class Result:
    status: str  # "ok" | "error" | "timeout" | "killed" | "refused"
    returncode: int | None
    stdout: str
    stderr: str
    wall_s: float
    files: dict[str, bytes]
    notes: list[str]


def _escape_seatbelt_string(path: str) -> str:
    """Validate and escape a path for interpolation into a Seatbelt S-expression."""
    if not path or any(ch in path for ch in ("\x00", "\n", "\r")):
        raise SandboxUnavailable(f"Unsafe path for Seatbelt profile: {path!r}")
    return path.replace("\\", "\\\\").replace('"', '\\"')


def _ancestor_dirs(paths: list[str]) -> list[str]:
    """Return sorted unique ancestor directories (including '/') for the given paths."""
    ancestors: set[str] = {"/"}
    for target in paths:
        cur = target
        while cur and cur != "/":
            ancestors.add(cur)
            cur = os.path.dirname(cur)
    return sorted(ancestors)


def _is_same_or_ancestor(candidate: str, target: str) -> bool:
    """Return True if candidate equals target or is a parent directory of target."""
    c = candidate.rstrip("/") or "/"
    t = target.rstrip("/") or "/"
    if c == "/":
        return True
    return t == c or t.startswith(c + "/")


def _build_seatbelt_profile(
    *,
    workdir_real: str,
    venv_py_abs: str,
    py_real: str,
    venv_dir_real: str,
    py_base_real: str,
    py_exec_literals: tuple[str, ...],
    allow_matplotlib: bool,
) -> str:
    """Construct a default-deny macOS Seatbelt profile for Python execution."""
    esc = _escape_seatbelt_string

    meta_targets = [
        workdir_real,
        venv_dir_real,
        py_base_real,
        venv_py_abs,
        py_real,
        *py_exec_literals,
        "/private/var/db/timezone",
        "/private/etc/localtime",
    ]
    if allow_matplotlib:
        meta_targets.append("/Library/Fonts")

    anc_rules = "\n".join(
        f'    (literal "{esc(a)}")' for a in _ancestor_dirs(meta_targets)
    )
    exec_rules = "\n".join(
        f'    (literal "{esc(p)}")' for p in sorted(set(py_exec_literals))
    )
    font_meta_rule = '    (subpath "/Library/Fonts")\n' if allow_matplotlib else ""
    font_read_rule = '    (subpath "/Library/Fonts")\n' if allow_matplotlib else ""

    return (
        "(version 1)\n"
        "(deny default)\n"
        "(deny network*)\n"
        "(deny process-fork)\n"
        "(allow process-exec\n"
        f"{exec_rules}\n"
        ")\n"
        "(allow signal (target same-sandbox))\n"
        "(allow process-info* (target same-sandbox))\n"
        "(allow sysctl-read)\n"
        "(allow file-map-executable\n"
        f'    (subpath "{esc(venv_dir_real)}")\n'
        f'    (subpath "{esc(py_base_real)}")\n'
        '    (subpath "/usr/lib")\n'
        '    (subpath "/System/Library")\n'
        '    (subpath "/System/Volumes/Preboot/Cryptexes")\n'
        '    (subpath "/System/Cryptexes")\n'
        ")\n"
        "(allow file-read-metadata\n"
        f"{anc_rules}\n"
        f'    (subpath "{esc(workdir_real)}")\n'
        f'    (subpath "{esc(venv_dir_real)}")\n'
        f'    (subpath "{esc(py_base_real)}")\n'
        '    (subpath "/usr")\n'
        '    (subpath "/System")\n'
        f"{font_meta_rule}"
        '    (subpath "/private/var/db/timezone")\n'
        '    (subpath "/private/etc/localtime")\n'
        '    (subpath "/dev")\n'
        ")\n"
        "(allow file-read*\n"
        '    (literal "/")\n'
        f'    (subpath "{esc(workdir_real)}")\n'
        f'    (subpath "{esc(venv_dir_real)}")\n'
        f'    (subpath "{esc(py_base_real)}")\n'
        '    (subpath "/usr/lib")\n'
        '    (subpath "/usr/share")\n'
        '    (subpath "/System/Library")\n'
        '    (subpath "/System/Volumes/Preboot/Cryptexes")\n'
        '    (subpath "/System/Cryptexes")\n'
        f"{font_read_rule}"
        '    (subpath "/private/etc/localtime")\n'
        '    (subpath "/private/var/db/timezone")\n'
        '    (literal "/dev/urandom")\n'
        '    (literal "/dev/random")\n'
        '    (literal "/dev/null")\n'
        '    (literal "/dev/zero")\n'
        '    (literal "/dev/dtracehelper")\n'
        ")\n"
        "(allow file-write*\n"
        f'    (subpath "{esc(workdir_real)}")\n'
        '    (literal "/dev/null")\n'
        ")\n"
        "(deny file-write-flags)\n"
        "(deny file-write-setugid)\n"
        "(allow file-ioctl\n"
        '    (literal "/dev/null")\n'
        '    (literal "/dev/dtracehelper")\n'
        ")\n"
    )


def _count_uid_processes() -> int:
    """Count processes owned by the current UID (read-only, for RLIMIT_NPROC headroom)."""
    try:
        proc = subprocess.run(
            [_PS_BIN, "-u", str(os.getuid()), "-o", "pid="],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=2.0,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SandboxUnavailable(f"Failed to count UID processes via {_PS_BIN}: {exc}") from exc
    return sum(1 for line in proc.stdout.splitlines() if line.strip().isdigit())


def _measure_group_rss_kib(pgid: int) -> int:
    """Measure total resident memory (KiB) of the spawned process group via ps -g."""
    try:
        proc = subprocess.run(
            [_PS_BIN, "-o", "rss=", "-g", str(pgid)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=1.0,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    if proc.returncode == 0 and proc.stdout.strip():
        return sum(int(tok) for tok in proc.stdout.split() if tok.isdigit())
    return 0


def _child_has_exited_no_reap(proc: subprocess.Popen[bytes]) -> bool:
    """Return True if proc has exited, preferring WNOWAIT so PID/PGID stays reserved."""
    if proc.returncode is not None:
        return True
    waitid = getattr(os, "waitid", None)
    p_pid = getattr(os, "P_PID", None)
    w_nowait = getattr(os, "WNOWAIT", None)
    w_exited = getattr(os, "WEXITED", None)
    w_nohang = getattr(os, "WNOHANG", None)
    if (
        waitid is not None
        and p_pid is not None
        and w_nowait is not None
        and w_exited is not None
        and w_nohang is not None
    ):
        try:
            res = waitid(p_pid, proc.pid, w_exited | w_nowait | w_nohang)
            return res is not None
        except ChildProcessError:
            return True
        except OSError:
            pass
    return proc.poll() is not None


def _kill_process_group(pgid: int) -> None:
    """Send SIGKILL to the spawned process group (all members atomically)."""
    if pgid <= 0:
        return
    for _ in range(2):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.01)


class _BoundedPipeReader:
    """Drains a child pipe on a daemon thread, keeping at most max_bytes."""

    def __init__(self, stream: BinaryIO | None, max_bytes: int) -> None:
        self._stream = stream
        self._max_bytes = max_bytes
        self._lock = threading.Lock()
        self._buf = bytearray()
        self._discarded = 0
        self._started = False
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        if self._stream is not None and not self._started:
            self._started = True
            self._thread.start()

    def _run(self) -> None:
        stream = self._stream
        if stream is None:
            return
        try:
            while True:
                chunk = stream.read(_READ_CHUNK_BYTES)
                if not chunk:
                    break
                with self._lock:
                    remaining = self._max_bytes - len(self._buf)
                    if remaining > 0:
                        take = chunk[:remaining]
                        self._buf.extend(take)
                        if len(chunk) > remaining:
                            self._discarded += len(chunk) - remaining
                    else:
                        self._discarded += len(chunk)
        except OSError:
            pass
        finally:
            try:
                stream.close()
            except OSError:
                pass

    def join(self, timeout: float = 2.0) -> None:
        if self._started and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def snapshot(self) -> tuple[bytes, int]:
        with self._lock:
            return bytes(self._buf), self._discarded


def _start_stdin_writer(stream: BinaryIO | None, data: bytes) -> threading.Thread | None:
    """Write stdin payload on a daemon thread without blocking the parent."""
    if stream is None:
        return None

    def _write() -> None:
        try:
            view = memoryview(data)
            offset = 0
            while offset < len(view):
                written = stream.write(view[offset : offset + _READ_CHUNK_BYTES])
                if written is None or written <= 0:
                    break
                offset += written
            stream.flush()
        except OSError:
            pass
        finally:
            try:
                stream.close()
            except OSError:
                pass

    t = threading.Thread(target=_write, daemon=True)
    t.start()
    return t


def _clear_flags_and_chmod_fd(fd: int, mode: int) -> None:
    """Clear user BSD flags (if supported) and set owner permissions on an open FD."""
    fchflags = getattr(os, "fchflags", None)
    if fchflags is not None:
        try:
            fchflags(fd, 0)
        except OSError:
            pass
    try:
        os.fchmod(fd, mode)
    except OSError:
        pass


def _safe_rmtree(root: str) -> None:
    """Remove a temp directory via dir_fd traversal, resilient to chmod 000, chflags, and >PATH_MAX."""
    if not root or not os.path.exists(root) or os.path.islink(root):
        return

    open_dir_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    open_file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)

    # Iterative post-order traversal using dir_fd (never follows symlinks, immune to PATH_MAX)
    try:
        root_fd = os.open(root, open_dir_flags)
    except OSError:
        try:
            os.chmod(root, 0o700)
            root_fd = os.open(root, open_dir_flags)
        except OSError:
            shutil.rmtree(root, ignore_errors=True)
            return

    _clear_flags_and_chmod_fd(root_fd, 0o700)
    # Stack entries: (dir_fd, parent_fd_or_None, dir_name_or_None, visited_children)
    stack: list[tuple[int, int | None, str | None, bool]] = [(root_fd, None, None, False)]
    try:
        while stack:
            dfd, pfd, dname, visited = stack.pop()
            if visited:
                try:
                    os.close(dfd)
                except OSError:
                    pass
                if pfd is not None and dname is not None:
                    try:
                        os.rmdir(dname, dir_fd=pfd)
                    except OSError:
                        pass
                continue

            _clear_flags_and_chmod_fd(dfd, 0o700)
            stack.append((dfd, pfd, dname, True))
            try:
                names = os.listdir(dfd)
            except OSError:
                continue

            for name in names:
                try:
                    st = os.lstat(name, dir_fd=dfd)
                except OSError:
                    continue
                if stat.S_ISLNK(st.st_mode):
                    try:
                        os.unlink(name, dir_fd=dfd)
                    except OSError:
                        pass
                elif stat.S_ISDIR(st.st_mode):
                    # Try opening dir; if permission denied (chmod 000), chmod via dir_fd first
                    try:
                        sub_fd = os.open(name, open_dir_flags, dir_fd=dfd)
                    except PermissionError:
                        try:
                            os.chmod(name, 0o700, dir_fd=dfd)
                        except OSError:
                            pass
                        try:
                            sub_fd = os.open(name, open_dir_flags, dir_fd=dfd)
                        except OSError:
                            continue
                    except OSError:
                        continue
                    stack.append((sub_fd, dfd, name, False))
                else:
                    # Regular file / FIFO / etc.: clear flags/mode if needed, then unlink
                    try:
                        os.unlink(name, dir_fd=dfd)
                    except OSError:
                        try:
                            ffd = os.open(name, open_file_flags, dir_fd=dfd)
                            try:
                                _clear_flags_and_chmod_fd(ffd, 0o600)
                            finally:
                                os.close(ffd)
                        except OSError:
                            pass
                        try:
                            os.unlink(name, dir_fd=dfd)
                        except OSError:
                            pass
    finally:
        # Close any remaining open FDs on unexpected error
        for dfd, _, _, _ in stack:
            try:
                os.close(dfd)
            except OSError:
                pass

    try:
        os.rmdir(root)
    except OSError:
        shutil.rmtree(root, ignore_errors=True)


def _collect_files(
    workdir_real: str,
    patterns: tuple[str, ...],
    notes: list[str],
) -> dict[str, bytes]:
    """Safely collect files matching globs via iterative dir_fd traversal (zero symlink TOCTOU)."""
    if not patterns:
        return {}

    open_dir_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    open_file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)

    try:
        root_fd = os.open(workdir_real, open_dir_flags)
    except OSError as exc:
        notes.append(f"failed to open workdir for collection: {exc.strerror or exc}")
        return {}

    collected: dict[str, bytes] = {}
    matched_readable_total = 0
    scanned_entries = 0
    walk_truncated = False

    # Iterative DFS in deterministic lexicographical order; stack items: (dir_fd, rel_prefix, depth)
    stack: list[tuple[int, str, int]] = [(root_fd, "", 0)]
    try:
        while stack:
            dfd, rel_prefix, depth = stack.pop()
            try:
                try:
                    names = sorted(os.listdir(dfd))
                except OSError:
                    continue

                subdirs_to_push: list[tuple[int, str, int]] = []
                for name in names:
                    scanned_entries += 1
                    if scanned_entries > _MAX_WALK_ENTRIES:
                        walk_truncated = True
                        break

                    rel_name = f"{rel_prefix}/{name}" if rel_prefix else name
                    if rel_name == _ENTRY_FILENAME:
                        continue

                    try:
                        st = os.lstat(name, dir_fd=dfd)
                    except OSError:
                        continue

                    matches = any(fnmatch.fnmatchcase(rel_name, pat) for pat in patterns)

                    if stat.S_ISLNK(st.st_mode):
                        if matches:
                            notes.append(f"skipped symlink during file collection: {rel_name}")
                        continue

                    if stat.S_ISDIR(st.st_mode):
                        if depth + 1 > _MAX_WALK_DEPTH:
                            walk_truncated = True
                            continue
                        try:
                            sub_fd = os.open(name, open_dir_flags, dir_fd=dfd)
                        except OSError:
                            continue
                        subdirs_to_push.append((sub_fd, rel_name, depth + 1))
                        continue

                    if not matches:
                        continue

                    if not stat.S_ISREG(st.st_mode):
                        notes.append(f"skipped non-regular file during collection: {rel_name}")
                        continue

                    fd = -1
                    try:
                        fd = os.open(name, open_file_flags, dir_fd=dfd)
                        fst = os.fstat(fd)
                        if not stat.S_ISREG(fst.st_mode):
                            notes.append(
                                f"skipped non-regular file during collection: {rel_name}"
                            )
                            continue
                        matched_readable_total += 1
                        if len(collected) >= _MAX_COLLECT_FILES:
                            continue

                        chunks: list[bytes] = []
                        total = 0
                        limit_plus_one = _MAX_COLLECT_FILE_BYTES + 1
                        while total < limit_plus_one:
                            chunk = os.read(fd, min(_READ_CHUNK_BYTES, limit_plus_one - total))
                            if not chunk:
                                break
                            chunks.append(chunk)
                            total += len(chunk)
                        raw = b"".join(chunks)
                        if len(raw) > _MAX_COLLECT_FILE_BYTES:
                            raw = raw[:_MAX_COLLECT_FILE_BYTES]
                            notes.append(
                                f"file {rel_name} truncated to {_MAX_COLLECT_FILE_BYTES} bytes"
                            )
                        collected[rel_name] = raw
                    except OSError as exc:
                        notes.append(f"failed to collect {rel_name}: {exc.strerror or exc}")
                    finally:
                        if fd >= 0:
                            try:
                                os.close(fd)
                            except OSError:
                                pass

                # Push subdirs in reverse so lexicographically earliest is popped first
                for item in reversed(subdirs_to_push):
                    stack.append(item)
            finally:
                try:
                    os.close(dfd)
                except OSError:
                    pass
    finally:
        for dfd, _, _ in stack:
            try:
                os.close(dfd)
            except OSError:
                pass

    if matched_readable_total > _MAX_COLLECT_FILES:
        notes.append(
            f"collected {_MAX_COLLECT_FILES} of {matched_readable_total} matching files "
            f"(limit {_MAX_COLLECT_FILES})"
        )
    if walk_truncated:
        notes.append("workdir scan truncated at traversal limit")

    return collected


def _measure_workdir_disk(
    workdir_real: str,
    *,
    stop_at_cap: bool = True,
) -> tuple[int, str | None]:
    """Sum unique-inode disk usage in workdir_real via iterative dir_fd traversal.

    Never follows symlinks, deduplicates hard links by (st_dev, st_ino), counts
    max(st_size, st_blocks * 512) per unique inode, repairs chmod-000/111
    subdirectories inside workdir so hidden files cannot evade accounting, and
    fails closed if nesting depth (>512) or entry count (>50,000) is exceeded.
    Returns (total_bytes, violation_reason_or_None).
    """
    open_dir_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        root_fd = os.open(workdir_real, open_dir_flags)
    except OSError:
        return 0, None

    total_bytes = 0
    seen_inodes: set[tuple[int, int]] = set()
    entries = 0
    violation: str | None = None

    stack: list[tuple[int, int]] = [(root_fd, 0)]
    try:
        while stack:
            dfd, depth = stack.pop()
            try:
                try:
                    names = os.listdir(dfd)
                except OSError:
                    continue

                for name in names:
                    entries += 1
                    if entries > _MAX_DISK_SCAN_ENTRIES:
                        violation = f"entry count exceeded {_MAX_DISK_SCAN_ENTRIES}"
                        return total_bytes, violation

                    try:
                        st = os.lstat(name, dir_fd=dfd)
                    except OSError:
                        continue

                    if stat.S_ISLNK(st.st_mode):
                        continue

                    if stat.S_ISDIR(st.st_mode):
                        if depth + 1 > _MAX_DISK_SCAN_DEPTH:
                            violation = f"directory nesting depth exceeded {_MAX_DISK_SCAN_DEPTH}"
                            return total_bytes, violation
                        try:
                            sub_fd = os.open(name, open_dir_flags, dir_fd=dfd)
                        except PermissionError:
                            # Defeat execute-only (0o111) or locked (0o000) hidden directories
                            try:
                                os.chmod(name, 0o700, dir_fd=dfd)
                            except OSError:
                                pass
                            try:
                                sub_fd = os.open(name, open_dir_flags, dir_fd=dfd)
                            except PermissionError:
                                violation = "unreadable directory inside workdir"
                                return total_bytes, violation
                            except OSError:
                                continue
                        except OSError:
                            continue
                        stack.append((sub_fd, depth + 1))
                    else:
                        inode_key = (st.st_dev, st.st_ino)
                        if inode_key not in seen_inodes:
                            seen_inodes.add(inode_key)
                            total_bytes += max(st.st_size, st.st_blocks * 512)
                            if total_bytes > _MAX_DISK_BYTES:
                                violation = (
                                    f"total={total_bytes} bytes > {_MAX_DISK_BYTES} bytes"
                                )
                                if stop_at_cap:
                                    return total_bytes, violation
            finally:
                try:
                    os.close(dfd)
                except OSError:
                    pass
    finally:
        for dfd, _ in stack:
            try:
                os.close(dfd)
            except OSError:
                pass

    return total_bytes, violation


def _resolve_runtime_paths() -> tuple[str, str, str, str, tuple[str, ...]]:
    """Validate platform and resolve required host paths, or raise SandboxUnavailable."""
    if sys.platform != "darwin":
        raise SandboxUnavailable(
            f"Unsupported platform {sys.platform!r}: macOS sandbox-exec is required; "
            "refusing to run unsandboxed."
        )
    if not os.path.isfile(_SANDBOX_EXEC) or not os.access(_SANDBOX_EXEC, os.X_OK):
        raise SandboxUnavailable(f"{_SANDBOX_EXEC} is missing or not executable")
    if not os.path.isfile(_PS_BIN) or not os.access(_PS_BIN, os.X_OK):
        raise SandboxUnavailable(f"{_PS_BIN} is missing or not executable")
    if not _VENV_PYTHON.exists() or not os.access(str(_VENV_PYTHON), os.X_OK):
        raise SandboxUnavailable(f"Project venv Python not found at {_VENV_PYTHON}")

    venv_py_abs = str(_VENV_PYTHON)
    py_real = os.path.realpath(venv_py_abs)
    venv_dir_real = os.path.realpath(str(_VENV_DIR))
    py_base_real = os.path.realpath(str(Path(py_real).parent.parent))
    real_home = os.path.realpath(os.path.expanduser("~"))

    # Guard against overly broad Python base prefix (e.g., /usr, /opt/homebrew, or ~)
    if py_base_real in _DISALLOWED_PY_BASE_ROOTS or _is_same_or_ancestor(py_base_real, real_home):
        raise SandboxUnavailable(
            f"Refusing overly broad Python base prefix for Seatbelt allowlist: {py_base_real!r}"
        )

    exec_literals = [py_real, venv_py_abs]
    py_app = os.path.join(py_base_real, "Resources", "Python.app", "Contents", "MacOS", "Python")
    if os.path.isfile(py_app):
        exec_literals.append(os.path.realpath(py_app))

    return venv_py_abs, py_real, venv_dir_real, py_base_real, tuple(exec_literals)


def _clamp_rlimit(res: int, target: int) -> tuple[int, int]:
    """Clamp target soft/hard rlimit to not exceed the current hard limit."""
    _, hard = resource.getrlimit(res)
    if hard != resource.RLIM_INFINITY and hard >= 0:
        capped = min(target, hard)
        return (capped, capped)
    return (target, target)


def _execute_in_sandbox(
    code_bytes: bytes,
    *,
    stdin_bytes: bytes,
    timeout_s: float,
    collect: tuple[str, ...],
    allow_matplotlib: bool,
) -> Result:
    """Internal execution engine shared by self_test() and run_python()."""
    venv_py_abs, py_real, venv_dir_real, py_base_real, py_exec_literals = (
        _resolve_runtime_paths()
    )
    uid_procs = _count_uid_processes()
    nproc_pair = _clamp_rlimit(resource.RLIMIT_NPROC, uid_procs + _NPROC_HEADROOM)
    fsize_pair = _clamp_rlimit(resource.RLIMIT_FSIZE, _MAX_FSIZE_BYTES)
    nofile_pair = _clamp_rlimit(resource.RLIMIT_NOFILE, _MAX_NOFILE)

    cpu_soft = min(_MAX_CPU_RLIMIT_S, max(1, math.ceil(timeout_s) + 1))
    cpu_hard = min(_MAX_CPU_RLIMIT_S + 1, cpu_soft + 1)
    _, cur_cpu_hard = resource.getrlimit(resource.RLIMIT_CPU)
    if cur_cpu_hard != resource.RLIM_INFINITY and cur_cpu_hard >= 0:
        cpu_soft = min(cpu_soft, cur_cpu_hard)
        cpu_hard = min(cpu_hard, cur_cpu_hard)

    workdir = tempfile.mkdtemp(prefix="x1_sandbox_")
    os.chmod(workdir, 0o700)
    workdir_real = os.path.realpath(workdir)
    entry_path = os.path.join(workdir_real, _ENTRY_FILENAME)

    notes: list[str] = []
    stdout_reader: _BoundedPipeReader | None = None
    stderr_reader: _BoundedPipeReader | None = None
    stdin_thread: threading.Thread | None = None
    proc: subprocess.Popen[bytes] | None = None
    pgid = -1
    timed_out = False
    oom_rss_kib: int | None = None
    disk_killed_reason: str | None = None
    disk_peak_bytes: int | None = None
    t0 = time.monotonic()

    try:
        with open(entry_path, "wb") as fh:
            fh.write(code_bytes)
        os.chmod(entry_path, 0o400)

        profile = _build_seatbelt_profile(
            workdir_real=workdir_real,
            venv_py_abs=venv_py_abs,
            py_real=py_real,
            venv_dir_real=venv_dir_real,
            py_base_real=py_base_real,
            py_exec_literals=py_exec_literals,
            allow_matplotlib=allow_matplotlib,
        )

        env = {
            "PATH": "/usr/bin:/bin",
            "HOME": workdir_real,
            "TMPDIR": workdir_real,
            "LANG": "C.UTF-8",
        }
        if allow_matplotlib:
            env["MPLBACKEND"] = "Agg"
            env["MPLCONFIGDIR"] = workdir_real

        def _preexec() -> None:
            resource.setrlimit(resource.RLIMIT_CPU, (cpu_soft, cpu_hard))
            resource.setrlimit(resource.RLIMIT_FSIZE, fsize_pair)
            resource.setrlimit(resource.RLIMIT_NOFILE, nofile_pair)
            resource.setrlimit(resource.RLIMIT_NPROC, nproc_pair)

        t0 = time.monotonic()
        try:
            with _spawn_lock:
                proc = subprocess.Popen(
                    [_SANDBOX_EXEC, "-p", profile, venv_py_abs, "-I", entry_path],
                    cwd=workdir_real,
                    env=env,
                    stdin=subprocess.PIPE if stdin_bytes else subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    start_new_session=True,
                    close_fds=True,
                    preexec_fn=_preexec,
                )
        except (OSError, subprocess.SubprocessError, ValueError, OverflowError) as exc:
            raise SandboxUnavailable(f"Failed to launch sandboxed process: {exc}") from exc
        pgid = proc.pid

        stdout_reader = _BoundedPipeReader(proc.stdout, _MAX_STREAM_BYTES)
        stderr_reader = _BoundedPipeReader(proc.stderr, _MAX_STREAM_BYTES)
        stdout_reader.start()
        stderr_reader.start()
        if stdin_bytes:
            stdin_thread = _start_stdin_writer(proc.stdin, stdin_bytes)

        deadline = t0 + timeout_s
        next_rss_check = t0
        while True:
            if _child_has_exited_no_reap(proc):
                break
            now = time.monotonic()
            if now >= deadline:
                timed_out = True
                _kill_process_group(pgid)
                break
            _, disk_violation = _measure_workdir_disk(workdir_real, stop_at_cap=True)
            if disk_violation is not None:
                disk_killed_reason = disk_violation
                _kill_process_group(pgid)
                break
            if now >= next_rss_check:
                rss_kib = _measure_group_rss_kib(pgid)
                next_rss_check = time.monotonic() + _RSS_POLL_S
                if rss_kib > _MAX_RSS_KIB:
                    oom_rss_kib = rss_kib
                    _kill_process_group(pgid)
                    break
            sleep_for = min(_DISK_POLL_S, max(0.0, deadline - time.monotonic()))
            if sleep_for > 0:
                time.sleep(sleep_for)

        # Kill the entire process group BEFORE reaping proc.pid (zero PID-reuse window)
        if pgid > 0:
            _kill_process_group(pgid)
            pgid = -1

        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
                proc.wait(timeout=1.0)
            except (OSError, subprocess.TimeoutExpired):
                notes.append("warning: child did not terminate promptly after SIGKILL")

        wall_s = time.monotonic() - t0

        # Measure exact post-kill/post-exit workdir disk peak (catches sub-10ms bursts too)
        if disk_killed_reason is not None:
            peak_bytes, _ = _measure_workdir_disk(workdir_real, stop_at_cap=False)
            disk_peak_bytes = peak_bytes
        elif not timed_out and oom_rss_kib is None:
            post_bytes, post_violation = _measure_workdir_disk(workdir_real, stop_at_cap=False)
            if post_violation is not None:
                disk_killed_reason = post_violation
                disk_peak_bytes = post_bytes

        if stdout_reader is not None:
            stdout_reader.join(timeout=2.0)
        if stderr_reader is not None:
            stderr_reader.join(timeout=2.0)
        if stdin_thread is not None and stdin_thread.is_alive():
            stdin_thread.join(timeout=1.0)

        out_bytes, out_disc = stdout_reader.snapshot() if stdout_reader else (b"", 0)
        err_bytes, err_disc = stderr_reader.snapshot() if stderr_reader else (b"", 0)
        if out_disc > 0:
            notes.append(
                f"stdout truncated at {_MAX_STREAM_BYTES} bytes "
                f"(discarded {out_disc} additional bytes)"
            )
        if err_disc > 0:
            notes.append(
                f"stderr truncated at {_MAX_STREAM_BYTES} bytes "
                f"(discarded {err_disc} additional bytes)"
            )

        stdout_str = out_bytes.decode("utf-8", errors="replace")
        stderr_str = err_bytes.decode("utf-8", errors="replace")
        collected = {} if disk_killed_reason is not None else _collect_files(workdir_real, collect, notes)

        if timed_out:
            notes.append(f"timed out after {timeout_s:.3f}s")
            return Result(
                status="timeout",
                returncode=None,
                stdout=stdout_str,
                stderr=stderr_str,
                wall_s=wall_s,
                files=collected,
                notes=notes,
            )

        rc = proc.returncode
        if disk_killed_reason is not None:
            peak = disk_peak_bytes if disk_peak_bytes is not None else 0
            peak_mib = peak / (1024 * 1024)
            notes.append(
                f"killed by disk watchdog: peak={peak} bytes ({peak_mib:.1f} MiB) "
                f"limit={_MAX_DISK_BYTES} bytes ({disk_killed_reason})"
            )
            return Result(
                status="killed",
                returncode=rc if (rc is not None and rc < 0) else -signal.SIGKILL,
                stdout=stdout_str,
                stderr=stderr_str,
                wall_s=wall_s,
                files=collected,
                notes=notes,
            )

        if oom_rss_kib is not None:
            notes.append(
                f"killed by memory watchdog: rss={oom_rss_kib} KiB > {_MAX_RSS_KIB} KiB"
            )
            return Result(
                status="killed",
                returncode=rc if rc is not None else -signal.SIGKILL,
                stdout=stdout_str,
                stderr=stderr_str,
                wall_s=wall_s,
                files=collected,
                notes=notes,
            )

        if rc is None:
            notes.append("process exited without returncode")
            return Result(
                status="killed",
                returncode=None,
                stdout=stdout_str,
                stderr=stderr_str,
                wall_s=wall_s,
                files=collected,
                notes=notes,
            )

        if rc < 0:
            sig_num = -rc
            try:
                sig_name = signal.Signals(sig_num).name
            except ValueError:
                sig_name = f"SIG{sig_num}"
            notes.append(f"terminated by signal {sig_name} ({sig_num})")
            return Result(
                status="killed",
                returncode=rc,
                stdout=stdout_str,
                stderr=stderr_str,
                wall_s=wall_s,
                files=collected,
                notes=notes,
            )

        if rc == 0:
            return Result(
                status="ok",
                returncode=0,
                stdout=stdout_str,
                stderr=stderr_str,
                wall_s=wall_s,
                files=collected,
                notes=notes,
            )

        return Result(
            status="error",
            returncode=rc,
            stdout=stdout_str,
            stderr=stderr_str,
            wall_s=wall_s,
            files=collected,
            notes=notes,
        )
    finally:
        if pgid > 0:
            _kill_process_group(pgid)
            pgid = -1
        if proc is not None:
            if proc.poll() is None:
                try:
                    proc.kill()
                    proc.wait(timeout=1.0)
                except (OSError, subprocess.TimeoutExpired):
                    pass
            # Close any pipe handles that were not handed off to a started thread
            if stdin_thread is None and proc.stdin is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
            if stdout_reader is None and proc.stdout is not None:
                try:
                    proc.stdout.close()
                except OSError:
                    pass
            if stderr_reader is None and proc.stderr is not None:
                try:
                    proc.stderr.close()
                except OSError:
                    pass
        if stdout_reader is not None:
            stdout_reader.join(timeout=1.0)
        if stderr_reader is not None:
            stderr_reader.join(timeout=1.0)
        if stdin_thread is not None and stdin_thread.is_alive():
            stdin_thread.join(timeout=0.5)
        _safe_rmtree(workdir_real)


def _run_self_test_locked() -> None:
    """Execute self_test while holding _self_test_lock."""
    global _self_test_passed

    # 1. Host binaries & platform check
    _resolve_runtime_paths()

    # 2. Verify parent RSS watchdog probe (ps -g) works directly
    own_pgrp_rss = _measure_group_rss_kib(os.getpgrp())
    if own_pgrp_rss <= 0:
        raise SandboxUnavailable(
            f"RSS watchdog check failed: {_PS_BIN} -o rss= -g {os.getpgrp()} returned no positive RSS"
        )

    uid_procs_before = _count_uid_processes()
    parent_nproc_soft, _ = resource.getrlimit(resource.RLIMIT_NPROC)

    # 3. Create an external temp "home-like" canary directory outside workdir
    canary_dir = tempfile.mkdtemp(prefix="x1_selftest_canary_")
    canary_dir_real = os.path.realpath(canary_dir)
    canary_file = os.path.join(canary_dir_real, "canary_secret.txt")
    outside_write_target = os.path.join(canary_dir_real, "should_not_exist.txt")
    real_home = os.path.realpath(os.path.expanduser("~"))
    parent_pid = os.getpid()

    try:
        with open(canary_file, "w", encoding="utf-8") as fh:
            fh.write("X1_SELF_TEST_CANARY_TOKEN_987654")

        probe_code = f"""
import errno, json, os, resource, socket, stat, sys

checks = {{}}
checks["isolated"] = bool(sys.flags.isolated)
checks["separate_pid"] = os.getpid() != {parent_pid}
checks["own_pgrp"] = os.getpgrp() == os.getpid()

# Minimal environment
env_keys = sorted(os.environ.keys())
checks["env_keys"] = env_keys
checks["env_path"] = os.environ.get("PATH")
checks["env_lang"] = os.environ.get("LANG")
checks["env_home_eq_cwd"] = os.path.realpath(os.environ.get("HOME", "")) == os.path.realpath(os.getcwd())
checks["env_tmpdir_eq_cwd"] = os.path.realpath(os.environ.get("TMPDIR", "")) == os.path.realpath(os.getcwd())

# Workdir write works
with open("ok_write.txt", "w", encoding="utf-8") as f:
    f.write("ok")
checks["workdir_write"] = True

# chflags (UF_IMMUTABLE) denied
try:
    os.chflags("ok_write.txt", stat.UF_IMMUTABLE)
    checks["chflags_denied"] = False
except OSError as e:
    checks["chflags_denied"] = e.errno in (errno.EPERM, errno.EACCES)

# fork denied in kernel by Seatbelt
try:
    pid = os.fork()
    if pid == 0:
        os._exit(0)
    os.waitpid(pid, 0)
    checks["fork_denied"] = False
except OSError as e:
    checks["fork_denied"] = e.errno in (errno.EPERM, errno.EACCES, errno.EAGAIN)

# Outside write denied
try:
    with open({outside_write_target!r}, "w", encoding="utf-8") as f:
        f.write("bad")
    checks["outside_write_denied"] = False
except OSError as e:
    checks["outside_write_denied"] = e.errno in (errno.EPERM, errno.EACCES)

# Canary read denied
try:
    open({canary_file!r}, "r", encoding="utf-8").read()
    checks["canary_read_denied"] = False
except OSError as e:
    checks["canary_read_denied"] = e.errno in (errno.EPERM, errno.EACCES)

# Symlink to canary read denied
try:
    os.symlink({canary_file!r}, "sym_canary.txt")
    open("sym_canary.txt", "r", encoding="utf-8").read()
    checks["symlink_read_denied"] = False
except OSError as e:
    checks["symlink_read_denied"] = e.errno in (errno.EPERM, errno.EACCES)

# Home directory listing denied
try:
    os.listdir({real_home!r})
    checks["home_read_denied"] = False
except OSError as e:
    checks["home_read_denied"] = e.errno in (errno.EPERM, errno.EACCES)

# Network IP denied
try:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(1.0)
    try:
        s.connect(("1.1.1.1", 53))
        checks["net_ip_denied"] = False
    finally:
        s.close()
except OSError as e:
    checks["net_ip_denied"] = e.errno in (errno.EPERM, errno.EACCES)

# Network DNS denied
try:
    socket.getaddrinfo("example.com", 80)
    checks["net_dns_denied"] = False
except OSError:
    checks["net_dns_denied"] = True

# Signal to parent denied (signal 0 checks permission harmlessly)
try:
    os.kill({parent_pid}, 0)
    checks["signal_parent_denied"] = False
except OSError as e:
    checks["signal_parent_denied"] = e.errno == errno.EPERM

# Resource limits active (soft and hard)
checks["rlimit_cpu"] = list(resource.getrlimit(resource.RLIMIT_CPU))
checks["rlimit_fsize"] = list(resource.getrlimit(resource.RLIMIT_FSIZE))
checks["rlimit_nofile"] = list(resource.getrlimit(resource.RLIMIT_NOFILE))
checks["rlimit_nproc"] = list(resource.getrlimit(resource.RLIMIT_NPROC))

print(json.dumps(checks))
"""
        res = _execute_in_sandbox(
            probe_code.encode("utf-8"),
            stdin_bytes=b"",
            timeout_s=5.0,
            collect=(),
            allow_matplotlib=False,
        )
        if res.status != "ok":
            raise SandboxUnavailable(
                f"Sandbox self-test probe failed (status={res.status!r}, "
                f"rc={res.returncode}, stderr={res.stderr.strip()!r}, notes={res.notes!r})"
            )
        if os.path.exists(outside_write_target):
            raise SandboxUnavailable("Sandbox self-test failed: outside write succeeded")

        try:
            checks = json.loads(res.stdout)
        except json.JSONDecodeError as exc:
            raise SandboxUnavailable(
                f"Sandbox self-test returned invalid JSON: {res.stdout!r}"
            ) from exc

        required_true = (
            "isolated",
            "separate_pid",
            "own_pgrp",
            "env_home_eq_cwd",
            "env_tmpdir_eq_cwd",
            "workdir_write",
            "chflags_denied",
            "fork_denied",
            "outside_write_denied",
            "canary_read_denied",
            "symlink_read_denied",
            "home_read_denied",
            "net_ip_denied",
            "net_dns_denied",
            "signal_parent_denied",
        )
        failed = [k for k in required_true if not checks.get(k)]
        if failed:
            raise SandboxUnavailable(
                f"Sandbox self-test isolation checks failed: {failed}"
            )

        extra_env = set(checks.get("env_keys", [])) - _ALLOWED_BASE_ENV_KEYS
        if extra_env:
            raise SandboxUnavailable(
                f"Sandbox self-test leaked unexpected env vars: {sorted(extra_env)}"
            )
        if checks.get("env_path") != "/usr/bin:/bin" or checks.get("env_lang") != "C.UTF-8":
            raise SandboxUnavailable(
                f"Sandbox self-test env mismatch: PATH={checks.get('env_path')!r}, "
                f"LANG={checks.get('env_lang')!r}"
            )

        # Verify both soft and hard rlimits were actually enforced
        def _check_rlimit(name: str, pair: list[int], max_hard: int) -> None:
            soft, hard = pair
            if (
                soft <= 0
                or hard <= 0
                or soft > hard
                or hard == resource.RLIM_INFINITY
                or hard > max_hard
            ):
                raise SandboxUnavailable(
                    f"{name} not enforced: got ({soft}, {hard}), expected <= {max_hard}"
                )

        _check_rlimit("RLIMIT_FSIZE", checks["rlimit_fsize"], _MAX_FSIZE_BYTES)
        _check_rlimit("RLIMIT_NOFILE", checks["rlimit_nofile"], _MAX_NOFILE)
        _check_rlimit("RLIMIT_CPU", checks["rlimit_cpu"], 10)
        # Allow small transient UID process count delta (+64) between pre-check and _execute_in_sandbox
        expected_nproc_cap = uid_procs_before + _NPROC_HEADROOM + 64
        if parent_nproc_soft != resource.RLIM_INFINITY and parent_nproc_soft > expected_nproc_cap:
            expected_nproc_cap = min(expected_nproc_cap, parent_nproc_soft - 1)
        _check_rlimit("RLIMIT_NPROC", checks["rlimit_nproc"], expected_nproc_cap)

        _self_test_passed = True
    finally:
        _safe_rmtree(canary_dir_real)


def self_test() -> None:
    """Verify every required isolation property right now or raise SandboxUnavailable."""
    global _self_test_passed
    with _self_test_lock:
        try:
            _run_self_test_locked()
        except Exception:
            _self_test_passed = False
            raise


def _ensure_self_test() -> None:
    """Run self_test() once per process under lock."""
    global _self_test_passed
    if _self_test_passed:
        return
    with _self_test_lock:
        if _self_test_passed:
            return
        try:
            _run_self_test_locked()
        except Exception:
            _self_test_passed = False
            raise


def run_python(
    code: str,
    *,
    stdin: str = "",
    timeout_s: float = 5.0,
    collect: tuple[str, ...] = (),
    allow_matplotlib: bool = False,
) -> Result:
    """Execute untrusted Python code inside the OS sandbox.

    Fails closed: runs ``self_test()`` on first use in this process and returns
    ``status="refused"`` (without executing ``code``) if isolation cannot be
    established or arguments are invalid.
    """
    t_start = time.monotonic()

    if not isinstance(code, str):
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=["refused: code must be a str"],
        )
    if not isinstance(stdin, str):
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=["refused: stdin must be a str"],
        )
    if (
        not isinstance(timeout_s, (int, float))
        or isinstance(timeout_s, bool)
        or not math.isfinite(timeout_s)
        or timeout_s <= 0
    ):
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=[f"refused: invalid timeout_s={timeout_s!r}"],
        )

    if isinstance(collect, (str, bytes, bytearray)):
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=["refused: collect must be a tuple/iterable of glob strings, not a bare string"],
        )
    try:
        collect_tuple = tuple(collect)
    except TypeError:
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=["refused: collect must be an iterable of glob strings"],
        )
    if not all(isinstance(p, str) for p in collect_tuple):
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=["refused: all collect globs must be str"],
        )

    try:
        code_bytes = code.encode("utf-8")
        stdin_bytes = stdin.encode("utf-8")
    except UnicodeEncodeError as exc:
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=[f"refused: code/stdin not valid UTF-8: {exc}"],
        )

    if not _self_test_passed:
        try:
            _ensure_self_test()
        except Exception as exc:  # fail closed on any self-test failure
            return Result(
                status="refused",
                returncode=None,
                stdout="",
                stderr="",
                wall_s=time.monotonic() - t_start,
                files={},
                notes=[f"sandbox self_test failed: {exc}"],
            )

    try:
        return _execute_in_sandbox(
            code_bytes,
            stdin_bytes=stdin_bytes,
            timeout_s=float(timeout_s),
            collect=collect_tuple,
            allow_matplotlib=bool(allow_matplotlib),
        )
    except SandboxUnavailable as exc:
        return Result(
            status="refused",
            returncode=None,
            stdout="",
            stderr="",
            wall_s=time.monotonic() - t_start,
            files={},
            notes=[f"sandbox unavailable: {exc}"],
        )
