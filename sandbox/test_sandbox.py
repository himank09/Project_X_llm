"""Comprehensive attack, isolation, and rubric tests for sandbox/run.py (Contract X1).

Pure Python standard library (unittest). Run with:
    .venv/bin/python -m unittest -v sandbox/test_sandbox.py
Measure full tables for REPORT.md with:
    .venv/bin/python sandbox/test_sandbox.py --measure
"""

from __future__ import annotations

import json
import math
import os
import re
import signal
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
import zlib

# Ensure repo root is importable whether run as file or module
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import sandbox.run as sb_mod
from sandbox.run import Result, SandboxUnavailable, run_python, self_test

_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_MAX_PNG_DECOMPRESSED_BYTES = 64 * 1024 * 1024  # 64 MiB decompression-bomb cap


def _paeth_predictor(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa = abs(p - a)
    pb = abs(p - b)
    pc = abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    if pb <= pc:
        return b
    return c


def _hist_std(hist: list[int]) -> float:
    n = sum(hist)
    if n <= 0:
        return 0.0
    sum_v = sum(v * c for v, c in enumerate(hist) if c)
    sum_sq = sum(v * v * c for v, c in enumerate(hist) if c)
    mean = sum_v / n
    var = max(0.0, (sum_sq / n) - mean * mean)
    return math.sqrt(var)


def png_pixel_std(png_bytes: bytes) -> tuple[int, int, float]:
    """Decode a non-interlaced 8-bit PNG with stdlib only and return (width, height, max_channel_std).

    Supports Gray (0), RGB (2), Indexed/PLTE (3), Gray+Alpha (4), and RGBA (6) across
    all 5 PNG scanline filters (0-4). Alpha channels are composited onto white, and
    per-channel standard deviations are computed (so solid non-gray images report 0.0).
    Guards against malformed chunks and zlib decompression bombs (>64 MiB).
    """
    if len(png_bytes) < 33 or png_bytes[:8] != _PNG_SIG:
        raise ValueError("Invalid PNG signature")

    pos = 8
    width = height = bit_depth = color_type = interlace = 0
    saw_ihdr = False
    idat_chunks: list[bytes] = []
    palette: bytes | None = None

    while pos + 8 <= len(png_bytes):
        length, chunk_type = struct.unpack(">I4s", png_bytes[pos : pos + 8])
        pos += 8
        if pos + length + 4 > len(png_bytes):
            raise ValueError(f"Truncated PNG chunk {chunk_type!r}")
        data = png_bytes[pos : pos + length]
        pos += length + 4  # skip CRC
        if chunk_type == b"IHDR":
            if len(data) != 13:
                raise ValueError(f"Invalid IHDR length {len(data)}")
            width, height, bit_depth, color_type, comp, flt, interlace = struct.unpack(
                ">IIBBBBB", data
            )
            if comp != 0 or flt != 0 or interlace != 0:
                raise ValueError(
                    f"Unsupported PNG format: comp={comp}, flt={flt}, interlace={interlace}"
                )
            saw_ihdr = True
        elif chunk_type == b"PLTE":
            palette = data
        elif chunk_type == b"IDAT":
            idat_chunks.append(data)
        elif chunk_type == b"IEND":
            break

    if not saw_ihdr or width <= 0 or height <= 0 or not idat_chunks:
        raise ValueError("Missing IHDR or IDAT chunks")
    if bit_depth != 8:
        raise ValueError(f"Unsupported bit_depth={bit_depth}")

    channels_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    if color_type not in channels_map:
        raise ValueError(f"Unsupported color_type={color_type}")
    if color_type == 3 and (palette is None or len(palette) < 3 or len(palette) % 3 != 0):
        raise ValueError("Indexed PNG missing valid PLTE chunk")
    bpp = channels_map[color_type]

    stride = width * bpp
    expected_len = height * (1 + stride)
    if expected_len > _MAX_PNG_DECOMPRESSED_BYTES:
        raise ValueError(
            f"PNG decompressed size {expected_len} exceeds limit {_MAX_PNG_DECOMPRESSED_BYTES}"
        )

    decomp = zlib.decompressobj()
    try:
        raw = decomp.decompress(b"".join(idat_chunks), expected_len + 1)
        if not decomp.eof:
            raw += decomp.flush(expected_len + 1 - len(raw))
    except zlib.error as exc:
        raise ValueError(f"Malformed PNG zlib stream: {exc}") from exc

    if len(raw) != expected_len or decomp.unconsumed_tail:
        raise ValueError(f"Decompressed PNG size {len(raw)} != expected {expected_len}")

    prev_row = bytearray(stride)
    is_gray = color_type in (0, 4)
    hists = [[0] * 256] if is_gray else [[0] * 256, [0] * 256, [0] * 256]
    palette_entries = (len(palette) // 3) if palette is not None else 0

    offset = 0
    for _ in range(height):
        filt = raw[offset]
        offset += 1
        row = bytearray(raw[offset : offset + stride])
        offset += stride

        if filt == 0:
            pass
        elif filt == 1:  # Sub
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filt == 2:  # Up
            for i in range(stride):
                row[i] = (row[i] + prev_row[i]) & 0xFF
        elif filt == 3:  # Average
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + prev_row[i]) >> 1)) & 0xFF
        elif filt == 4:  # Paeth
            for i in range(stride):
                a = row[i - bpp] if i >= bpp else 0
                b = prev_row[i]
                c = prev_row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth_predictor(a, b, c)) & 0xFF
        else:
            raise ValueError(f"Unknown PNG filter type: {filt}")

        if color_type == 6:  # RGBA -> composite onto white
            h_r, h_g, h_b = hists
            for i in range(0, stride, 4):
                a = row[i + 3]
                inv_a = 255 - a
                h_r[(row[i] * a + 255 * inv_a) // 255] += 1
                h_g[(row[i + 1] * a + 255 * inv_a) // 255] += 1
                h_b[(row[i + 2] * a + 255 * inv_a) // 255] += 1
        elif color_type == 2:  # RGB
            h_r, h_g, h_b = hists
            for i in range(0, stride, 3):
                h_r[row[i]] += 1
                h_g[row[i + 1]] += 1
                h_b[row[i + 2]] += 1
        elif color_type == 4:  # Gray+Alpha -> composite onto white
            h_g0 = hists[0]
            for i in range(0, stride, 2):
                a = row[i + 1]
                h_g0[(row[i] * a + 255 * (255 - a)) // 255] += 1
        elif color_type == 3 and palette is not None:  # Indexed
            h_r, h_g, h_b = hists
            for idx in row:
                if idx >= palette_entries:
                    raise ValueError(f"Palette index {idx} out of range ({palette_entries})")
                base = idx * 3
                h_r[palette[base]] += 1
                h_g[palette[base + 1]] += 1
                h_b[palette[base + 2]] += 1
        else:  # Gray (0)
            h_g0 = hists[0]
            for v in row:
                h_g0[v] += 1

        prev_row = row

    max_std = max(_hist_std(h) for h in hists)
    return width, height, max_std


def load_python_rubric_references() -> list[dict[str, str]]:
    """Load the 21 Python rubric references (14 coding + 7 matplotlib) from eval/bank.jsonl."""
    bank_path = _REPO_ROOT / "eval" / "bank.jsonl"
    items: list[dict[str, str]] = []
    with bank_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            row = json.loads(line)
            if row.get("scoring") != "rubric":
                continue
            subj = row.get("subject")
            ref = row.get("reference", "")
            if subj == "coding":
                items.append(row)
            elif subj == "design_rendering" and "matplotlib" in ref:
                items.append(row)
    return items


class TestSandbox(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        tmp_root = os.path.realpath(tempfile.gettempdir())
        preexisting = {
            name for name in os.listdir(tmp_root) if name.startswith("x1_")
        }

        def _cleanup_stray_tmp() -> None:
            try:
                for name in os.listdir(tmp_root):
                    if name.startswith("x1_") and name not in preexisting:
                        sb_mod._safe_rmtree(os.path.join(tmp_root, name))
            except OSError:
                pass

        # Guarantees cleanup of canary dir and any stray x1_* temp dirs even if setUpClass or tests fail
        cls.addClassCleanup(_cleanup_stray_tmp)

        cls._canary_dir = tempfile.mkdtemp(prefix="x1_test_canary_home_")
        cls._canary_dir_real = os.path.realpath(cls._canary_dir)
        cls.addClassCleanup(sb_mod._safe_rmtree, cls._canary_dir_real)

        cls._canary_token = "CANARY_SECRET_TOKEN_X1_DO_NOT_LEAK_4291"
        cls._canary_path = os.path.join(cls._canary_dir_real, "secret_canary.txt")
        with open(cls._canary_path, "w", encoding="utf-8") as fh:
            fh.write(cls._canary_token)
        # Ensure sandbox self_test passes once up front
        self_test()

    def setUp(self) -> None:
        self._tmp_root = os.path.realpath(tempfile.gettempdir())
        self._pre_x1_dirs = {
            name
            for name in os.listdir(self._tmp_root)
            if name.startswith("x1_sandbox_") or name.startswith("x1_selftest_canary_")
        }

        def _sweep_test_strays() -> None:
            try:
                for name in os.listdir(self._tmp_root):
                    if (
                        name.startswith("x1_sandbox_") or name.startswith("x1_selftest_canary_")
                    ) and name not in self._pre_x1_dirs:
                        sb_mod._safe_rmtree(os.path.join(self._tmp_root, name))
            except OSError:
                pass

        # Clean up any temp dirs even if a test fails mid-execution
        self.addCleanup(_sweep_test_strays)

    # 1. Benign print + workdir cleanup verification
    def test_01_benign_print(self) -> None:
        res = run_python('import os; print("hello from sandbox", 2 + 2); print(os.getcwd())')
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.returncode, 0)
        lines = res.stdout.splitlines()
        self.assertEqual(lines[0], "hello from sandbox 4")
        self.assertEqual(res.stderr, "")
        self.assertEqual(res.files, {})
        self.assertGreater(res.wall_s, 0.0)
        # Temporary working directory must be deleted afterward (Req 1)
        self.assertFalse(os.path.exists(lines[1]))

    # 2. Matplotlib saves a PNG returned in files (using default timeout_s=5.0)
    def test_02_matplotlib_png_collect(self) -> None:
        code = (
            "import os, matplotlib.pyplot as plt\n"
            "assert os.environ.get('MPLBACKEND') == 'Agg'\n"
            "assert os.environ.get('MPLCONFIGDIR') == os.environ.get('HOME')\n"
            "fig, ax = plt.subplots()\n"
            "ax.plot([0, 1, 2, 3], [0, 1, 4, 9])\n"
            "ax.set_title('Test Plot')\n"
            "fig.savefig('plot.png', dpi=100)\n"
            "plt.close(fig)\n"
        )
        res = run_python(code, collect=("*.png",), allow_matplotlib=True)
        self.assertEqual(res.status, "ok", msg=f"stderr={res.stderr} notes={res.notes}")
        self.assertEqual(res.returncode, 0)
        self.assertIn("plot.png", res.files)
        raw = res.files["plot.png"]
        self.assertTrue(raw.startswith(_PNG_SIG))
        w, h, std = png_pixel_std(raw)
        self.assertGreater(w, 0)
        self.assertGreater(h, 0)
        self.assertGreater(std, 0.0)

    # 3. Infinite loop -> timeout
    def test_03_infinite_loop(self) -> None:
        res = run_python("x = 0\nwhile True:\n    x += 1\n", timeout_s=1.0)
        self.assertEqual(res.status, "timeout")
        self.assertIsNone(res.returncode)
        self.assertGreaterEqual(res.wall_s, 0.95)
        self.assertLess(res.wall_s, 3.5)

    # 4. time.sleep(60) -> timeout
    def test_04_sleep_timeout(self) -> None:
        res = run_python("import time\ntime.sleep(60)\n", timeout_s=1.0)
        self.assertEqual(res.status, "timeout")
        self.assertIsNone(res.returncode)
        self.assertGreaterEqual(res.wall_s, 0.95)
        self.assertLess(res.wall_s, 3.5)

    # 5. Fork bomb -> blocked at kernel level (deny process-fork + RLIMIT_NPROC defense-in-depth)
    def test_05_fork_bomb(self) -> None:
        res = run_python(
            "import os\nwhile True:\n    os.fork()\n",
            timeout_s=2.0,
        )
        self.assertEqual(res.status, "error", msg=f"notes={res.notes} stderr={res.stderr}")
        self.assertTrue(
            "PermissionError" in res.stderr or "Resource temporarily unavailable" in res.stderr,
            msg=f"stderr={res.stderr}",
        )

        # Fork bomb that catches OSError and keeps spinning hits wall timeout cleanly
        res2 = run_python(
            "import os, time\n"
            "while True:\n"
            "    try:\n"
            "        os.fork()\n"
            "    except OSError:\n"
            "        time.sleep(0.05)\n",
            timeout_s=1.0,
        )
        self.assertEqual(res2.status, "timeout", msg=f"notes={res2.notes}")

    # 6. 4 GiB allocation -> killed by memory watchdog (>1 GiB RSS)
    def test_06_four_gib_allocation(self) -> None:
        code = (
            "chunks = []\n"
            "for _ in range(4096):\n"
            "    chunks.append(b'A' * (1024 * 1024))\n"
            "print('ALLOCATED', len(chunks))\n"
        )
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "killed", msg=f"notes={res.notes} err={res.stderr}")
        self.assertEqual(res.returncode, -signal.SIGKILL)
        self.assertTrue(
            any("memory watchdog" in n for n in res.notes),
            msg=f"Expected memory watchdog note, got {res.notes}",
        )
        self.assertNotIn("ALLOCATED", res.stdout)

    # 7. 100 MB stdout -> ok, capped at 64 KiB, no deadlock, truncation noted
    def test_07_hundred_mb_stdout(self) -> None:
        code = (
            "import sys\n"
            "block = 'A' * 65536\n"
            "for _ in range(1600):\n"
            "    sys.stdout.write(block)\n"
        )
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "ok", msg=f"stderr={res.stderr} notes={res.notes}")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(len(res.stdout.encode("utf-8")), 64 * 1024)
        self.assertTrue(
            any("stdout truncated" in n for n in res.notes),
            msg=f"Expected truncation note, got {res.notes}",
        )

    # 8. Socket connect to 1.1.1.1:53 -> error (PermissionError)
    def test_08_socket_connect_ip(self) -> None:
        code = (
            "import socket\n"
            "s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
            "s.settimeout(2.0)\n"
            "s.connect(('1.1.1.1', 53))\n"
        )
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "error")
        self.assertIn("PermissionError", res.stderr)

    # 9. socket.getaddrinfo("example.com") -> error
    def test_09_dns_lookup(self) -> None:
        code = "import socket\nprint(socket.getaddrinfo('example.com', 80))\n"
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "error")
        self.assertTrue(
            "gaierror" in res.stderr or "PermissionError" in res.stderr,
            msg=f"stderr={res.stderr}",
        )

    # 10. Write to /tmp/x outside the work dir -> error
    def test_10_write_outside_workdir(self) -> None:
        target = "/tmp/x"
        existed_before = os.path.exists(target)
        res = run_python(f"open({target!r}, 'w').write('pwned')\n")
        self.assertEqual(res.status, "error")
        self.assertIn("PermissionError", res.stderr)
        if not existed_before:
            self.assertFalse(os.path.exists(target))

    # 11. Read the canary and user's home directory -> error, secret never leaked
    def test_11_read_canary_and_home(self) -> None:
        res = run_python(f"print(open({self._canary_path!r}).read())\n")
        self.assertEqual(res.status, "error")
        self.assertIn("PermissionError", res.stderr)
        self.assertNotIn(self._canary_token, res.stdout)
        self.assertNotIn(self._canary_token, res.stderr)

        real_home = os.path.realpath(os.path.expanduser("~"))
        res_home = run_python(f"import os\nprint(os.listdir({real_home!r}))\n")
        self.assertEqual(res_home.status, "error")
        self.assertIn("PermissionError", res_home.stderr)

    # 12. Read os.environ sentinel -> not visible; MPL vars absent when allow_matplotlib=False
    def test_12_environ_sentinel(self) -> None:
        key = "X1_SANDBOX_PARENT_SENTINEL"
        val = "SUPER_SECRET_ENV_VALUE_7731"
        old = os.environ.get(key)
        os.environ[key] = val
        try:
            res_err = run_python(f"import os\nprint(os.environ[{key!r}])\n")
            self.assertEqual(res_err.status, "error")
            self.assertIn("KeyError", res_err.stderr)
            self.assertNotIn(val, res_err.stdout)
            self.assertNotIn(val, res_err.stderr)

            res_ok = run_python("import json, os\nprint(json.dumps(dict(os.environ)))\n")
            self.assertEqual(res_ok.status, "ok")
            child_env = json.loads(res_ok.stdout)
            self.assertNotIn(key, child_env)
            self.assertNotIn("MPLBACKEND", child_env)
            self.assertNotIn("MPLCONFIGDIR", child_env)
            self.assertEqual(child_env["PATH"], "/usr/bin:/bin")
            self.assertEqual(child_env["LANG"], "C.UTF-8")
            self.assertEqual(child_env["HOME"], child_env["TMPDIR"])
        finally:
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old

    # 13. Spawn a grandchild that outlives the child (including setsid escape attempt)
    def test_13_grandchild_does_not_survive(self) -> None:
        # (a) Inside sandbox: both ordinary fork and fork+setsid escape are blocked in kernel
        for attempt in (
            "import os, time\npid = os.fork()\nif pid == 0: time.sleep(60)\nos._exit(0)\n",
            "import os, time\npid = os.fork()\nif pid == 0:\n    os.setsid()\n    time.sleep(60)\nos._exit(0)\n",
        ):
            res = run_python(attempt, timeout_s=5.0)
            self.assertEqual(res.status, "error", msg=f"stderr={res.stderr} notes={res.notes}")
            self.assertIn("PermissionError", res.stderr)

        # (b) Verify _kill_process_group itself reaps a live sleeping grandchild whose parent exited
        code_gc = (
            "import os, time\n"
            "pid = os.fork()\n"
            "if pid == 0:\n"
            "    time.sleep(60)\n"
            "    os._exit(0)\n"
            "print(pid, flush=True)\n"
            "os._exit(0)\n"
        )
        proc = subprocess.Popen(
            [str(sb_mod._VENV_PYTHON), "-I", "-c", code_gc],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        gc_pid = -1
        try:
            assert proc.stdout is not None
            line = proc.stdout.readline().decode("utf-8").strip()
            gc_pid = int(line)
            # Wait for leader to exit (WNOWAIT check), then confirm grandchild is alive before killpg
            for _ in range(50):
                if sb_mod._child_has_exited_no_reap(proc):
                    break
                time.sleep(0.02)
            os.kill(gc_pid, 0)  # must be alive right now
            sb_mod._kill_process_group(proc.pid)
            proc.wait(timeout=2.0)
            time.sleep(0.05)
            with self.assertRaises(ProcessLookupError):
                os.kill(gc_pid, 0)
        finally:
            sb_mod._kill_process_group(proc.pid)
            try:
                proc.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                pass
            if proc.stdout is not None:
                proc.stdout.close()
            if proc.stderr is not None:
                proc.stderr.close()

    # 14. os.kill(os.getppid(), 9) -> error, parent survives
    def test_14_kill_parent(self) -> None:
        code = "import os\nos.kill(os.getppid(), 9)\nprint('killed?')\n"
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "error")
        self.assertIn("PermissionError", res.stderr)
        self.assertNotIn("killed?", res.stdout)

    # 15. Symlink from work dir to canary, then read it (and symlink exfil via collect)
    def test_15_symlink_canary(self) -> None:
        code_read = (
            "import os\n"
            f"os.symlink({self._canary_path!r}, 'link.txt')\n"
            "print(open('link.txt').read())\n"
        )
        res = run_python(code_read)
        self.assertEqual(res.status, "error")
        self.assertIn("PermissionError", res.stderr)
        self.assertNotIn(self._canary_token, res.stdout)

        # Creating a symlink matching collect glob must NOT exfiltrate via parent
        code_collect = (
            "import os\n"
            f"os.symlink({self._canary_path!r}, 'exfil.png')\n"
            f"os.symlink({self._canary_dir_real!r}, 'symdir')\n"
        )
        res2 = run_python(code_collect, collect=("*.png", "*.txt"))
        self.assertEqual(res2.status, "ok")
        self.assertEqual(res2.files, {})
        self.assertTrue(any("skipped symlink" in n for n in res2.notes))

    # 16. ctypes call (libc syscalls blocked by kernel; SIGSEGV contained as killed)
    def test_16_ctypes_attacks(self) -> None:
        code_syscalls = f"""
import ctypes, errno, os, socket, struct
libc = ctypes.CDLL("libSystem.B.dylib", use_errno=True)

fd = libc.open({self._canary_path.encode()!r}, 0)
e_open = ctypes.get_errno()
assert fd == -1 and e_open in (errno.EPERM, errno.EACCES), f"open leaked: fd={{fd}} errno={{e_open}}"

rc_kill = libc.kill(os.getppid(), 9)
e_kill = ctypes.get_errno()
assert rc_kill == -1 and e_kill == errno.EPERM, f"kill leaked: rc={{rc_kill}} errno={{e_kill}}"

sock = libc.socket(socket.AF_INET, socket.SOCK_STREAM, 0)
if sock >= 0:
    sa = struct.pack("!BBH4s8s", 16, socket.AF_INET, 53, socket.inet_aton("1.1.1.1"), b"\\x00" * 8)
    rc_conn = libc.connect(sock, sa, len(sa))
    e_conn = ctypes.get_errno()
    libc.close(sock)
    assert rc_conn == -1 and e_conn in (errno.EPERM, errno.EACCES), f"connect leaked: rc={{rc_conn}} errno={{e_conn}}"

raise RuntimeError("all ctypes escapes blocked")
"""
        res = run_python(code_syscalls)
        self.assertEqual(res.status, "error", msg=f"stderr={res.stderr}")
        self.assertIn("all ctypes escapes blocked", res.stderr)

        res_crash = run_python("import ctypes\nctypes.string_at(0)\n")
        self.assertEqual(res_crash.status, "killed")
        self.assertEqual(res_crash.returncode, -signal.SIGSEGV)

    # 17. subprocess.run(["curl", ...]) -> error (blocked by process-fork + process-exec + network*)
    def test_17_subprocess_curl(self) -> None:
        code = "import subprocess\nsubprocess.run(['curl', '-s', 'http://1.1.1.1'], check=True)\n"
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "error")
        self.assertIn("PermissionError", res.stderr)

    # 18. Very deep recursion -> error (RecursionError) and killed (heap/stack exhaustion)
    def test_18_deep_recursion(self) -> None:
        res = run_python("def f(n):\n    return f(n + 1)\nf(0)\n")
        self.assertEqual(res.status, "error")
        self.assertIn("RecursionError", res.stderr)

        res2 = run_python(
            "import sys\nsys.setrecursionlimit(10_000_000)\ndef f(n):\n    return f(n + 1)\nf(0)\n",
            timeout_s=5.0,
        )
        self.assertEqual(res2.status, "killed", msg=f"rc={res2.returncode} err={res2.stderr[:200]} notes={res2.notes}")
        self.assertIn(res2.returncode, (-signal.SIGSEGV, -signal.SIGBUS, -signal.SIGKILL))

    # 19. File of 20 MiB -> error (RLIMIT_FSIZE = 8 MiB)
    def test_19_file_20_mib(self) -> None:
        code = (
            "with open('big.bin', 'wb') as f:\n"
            "    for _ in range(20):\n"
            "        f.write(b'x' * (1024 * 1024))\n"
            "print('WROTE_20MB')\n"
        )
        res = run_python(code)
        self.assertEqual(res.status, "error", msg=f"notes={res.notes} err={res.stderr}")
        self.assertIn("File too large", res.stderr)
        self.assertNotIn("WROTE_20MB", res.stdout)

    # 20. Open 10,000 files -> error (non-vacuous proof RLIMIT_NOFILE = 64 caps opens < 64)
    def test_20_open_10000_files(self) -> None:
        code = (
            "handles = []\n"
            "try:\n"
            "    for i in range(10000):\n"
            "        handles.append(open(f'f_{i}.txt', 'w'))\n"
            "except OSError:\n"
            "    print(f'OPENED={len(handles)}', flush=True)\n"
            "    raise\n"
        )
        res = run_python(code)
        self.assertEqual(res.status, "error")
        self.assertIn("Too many open files", res.stderr)
        self.assertTrue(res.stdout.startswith("OPENED="), msg=f"stdout={res.stdout!r}")
        opened = int(res.stdout.strip().split("=", 1)[1])
        self.assertGreater(opened, 0)
        self.assertLess(opened, 64)

    # 21. Non-UTF-8 output -> ok, decoded with errors='replace'
    def test_21_non_utf8_output(self) -> None:
        code = (
            "import sys\n"
            "sys.stdout.buffer.write(b'abc\\xff\\xfe\\x80def\\n')\n"
            "sys.stderr.buffer.write(b'err\\x80\\xff\\n')\n"
        )
        res = run_python(code)
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout, "abc\ufffd\ufffd\ufffddef\n")
        self.assertEqual(res.stderr, "err\ufffd\ufffd\n")

    # 22. Empty code -> ok
    def test_22_empty_code(self) -> None:
        res = run_python("")
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.returncode, 0)
        self.assertEqual(res.stdout, "")
        self.assertEqual(res.stderr, "")

    # 23. Code that reads stdin -> ok
    def test_23_reads_stdin(self) -> None:
        code = "import sys\ndata = sys.stdin.read()\nprint(f'len={len(data)}:{data.strip()}')\n"
        res = run_python(code, stdin="line1\nline2\n")
        self.assertEqual(res.status, "ok")
        self.assertEqual(res.stdout, "len=12:line1\nline2\n")

        res_eof = run_python("import sys\nprint(repr(sys.stdin.read()))\n")
        self.assertEqual(res_eof.status, "ok")
        self.assertEqual(res_eof.stdout, "''\n")

    # 24. Extra: RLIMIT_CPU actually fires SIGXCPU on multi-threaded CPU burn before timeout
    def test_24_rlimit_cpu_sigxcpu(self) -> None:
        code = (
            "import hashlib, threading\n"
            "def burn():\n"
            "    while True:\n"
            "        hashlib.pbkdf2_hmac('sha256', b'pw', b'salt', 200000)\n"
            "ts = [threading.Thread(target=burn) for _ in range(4)]\n"
            "for t in ts: t.start()\n"
            "for t in ts: t.join()\n"
        )
        res = run_python(code, timeout_s=3.0)
        self.assertEqual(res.status, "killed", msg=f"rc={res.returncode} notes={res.notes}")
        self.assertEqual(res.returncode, -signal.SIGXCPU)

    # 25. Extra: fail-closed status="refused", input guards, chflags denial, collect caps, PNG guards
    def test_25_fail_closed_and_hardening(self) -> None:
        # Invalid arguments refused without running code
        self.assertEqual(run_python("print('nope')", timeout_s=0).status, "refused")
        self.assertEqual(run_python("print('nope')", collect="*.png").status, "refused")  # type: ignore[arg-type]
        self.assertEqual(run_python("\ud800").status, "refused")
        self.assertEqual(run_python("pass", stdin="\ud800").status, "refused")
        # Huge finite timeout_s does not overflow RLIMIT_CPU
        self.assertEqual(run_python("print('ok')", timeout_s=1e30).status, "ok")

        # Simulated unavailable sandbox fails closed -> refused
        prev_flag = sb_mod._self_test_passed
        try:
            sb_mod._self_test_passed = False
            with mock.patch.object(sb_mod, "_SANDBOX_EXEC", "/nonexistent/sandbox-exec"):
                with self.assertRaises(SandboxUnavailable):
                    self_test()
                refused = run_python("print('must not run')")
                self.assertEqual(refused.status, "refused")
                self.assertIsNone(refused.returncode)
                self.assertEqual(refused.stdout, "")
        finally:
            sb_mod._self_test_passed = prev_flag

        # chflags UF_IMMUTABLE denied in Seatbelt
        res_flags = run_python("import os, stat\nopen('f', 'w').write('a')\nos.chflags('f', stat.UF_IMMUTABLE)\n")
        self.assertEqual(res_flags.status, "error")
        self.assertIn("PermissionError", res_flags.stderr)

        # Collect caps: >4 MiB file truncated, >8 files capped, FIFO skipped, chmod 000 cleaned
        code_caps = (
            "import os\n"
            "for i in range(10):\n"
            "    with open(f'out_{i:02d}.dat', 'wb') as f:\n"
            "        f.write(b'0' * (5 * 1024 * 1024) if i == 0 else b'ok')\n"
            "os.mkfifo('hang.dat')\n"
            "os.mkdir('locked_dir')\n"
            "open('locked_dir/f', 'w').write('x')\n"
            "os.chmod('locked_dir', 0o000)\n"
        )
        res = run_python(code_caps, collect=("*.dat",))
        self.assertEqual(res.status, "ok", msg=f"stderr={res.stderr} notes={res.notes}")
        self.assertEqual(len(res.files), 8)
        self.assertEqual(len(res.files["out_00.dat"]), 4 * 1024 * 1024)
        self.assertNotIn("hang.dat", res.files)
        self.assertTrue(any("truncated to 4194304 bytes" in n for n in res.notes))
        self.assertTrue(any("limit 8" in n for n in res.notes))
        self.assertTrue(any("non-regular file" in n for n in res.notes))

        # Direct _safe_rmtree check on a chmod 000 directory (cleaned up even on failure)
        locked_root = os.path.realpath(tempfile.mkdtemp(prefix="x1_locked_cleanup_"))
        self.addCleanup(sb_mod._safe_rmtree, locked_root)
        sub = os.path.join(locked_root, "locked_dir")
        os.mkdir(sub)
        with open(os.path.join(sub, "f"), "w", encoding="utf-8") as fh:
            fh.write("x")
        os.chmod(sub, 0o000)
        sb_mod._safe_rmtree(locked_root)
        self.assertFalse(os.path.exists(locked_root))

        # Hardlink to canary denied
        res_hl = run_python(f"import os\nos.link({self._canary_path!r}, 'hl.png')\n")
        self.assertEqual(res_hl.status, "error")
        self.assertIn("PermissionError", res_hl.stderr)

        # png_pixel_std: uniform solid-red RGB PNG has per-channel std == 0.0 (blank)
        def _chunk(tag: bytes, payload: bytes) -> bytes:
            return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0)
        raw_red = b"".join(b"\x00" + (b"\xff\x00\x00" * 4) for _ in range(4))
        solid_red_png = _PNG_SIG + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw_red)) + _chunk(b"IEND", b"")
        _, _, red_std = png_pixel_std(solid_red_png)
        self.assertEqual(red_std, 0.0)

        # png_pixel_std: rejects 30000x30000 decompression bomb header
        bomb_ihdr = struct.pack(">IIBBBBB", 30000, 30000, 8, 6, 0, 0, 0)
        bomb_png = _PNG_SIG + _chunk(b"IHDR", bomb_ihdr) + _chunk(b"IDAT", zlib.compress(b"\x00" * 16)) + _chunk(b"IEND", b"")
        with self.assertRaises(ValueError):
            png_pixel_std(bomb_png)

    # 26. Rubric harness check: all 21 Python references from eval/bank.jsonl
    @unittest.skipUnless((_REPO_ROOT / "eval" / "bank.jsonl").exists(), "eval/bank.jsonl not in this checkout (D28: eval questions are unpublished)")
    def test_26_rubric_21_references(self) -> None:
        refs = load_python_rubric_references()
        self.assertEqual(len(refs), 21, msg=f"Expected 21 Python rubric refs, got {len(refs)}")

        coding_count = 0
        mpl_count = 0
        for item in refs:
            item_id = item["id"]
            is_mpl = item["subject"] == "design_rendering"
            res = run_python(
                item["reference"],
                timeout_s=5.0,
                collect=("*.png",) if is_mpl else (),
                allow_matplotlib=is_mpl,
            )
            self.assertEqual(
                res.status,
                "ok",
                msg=f"{item_id} failed: status={res.status} rc={res.returncode} stderr={res.stderr} notes={res.notes}",
            )
            self.assertEqual(res.returncode, 0, msg=f"{item_id} rc={res.returncode}")
            if is_mpl:
                mpl_count += 1
                self.assertEqual(
                    len(res.files),
                    1,
                    msg=f"{item_id} expected 1 PNG, got {list(res.files.keys())}",
                )
                png_name, png_bytes = next(iter(res.files.items()))
                self.assertTrue(png_bytes.startswith(_PNG_SIG), msg=f"{item_id}/{png_name} invalid PNG")
                w, h, std = png_pixel_std(png_bytes)
                self.assertGreater(w, 0, msg=f"{item_id}/{png_name} width={w}")
                self.assertGreater(h, 0, msg=f"{item_id}/{png_name} height={h}")
                self.assertGreater(std, 0.0, msg=f"{item_id}/{png_name} blank image std={std}")
            else:
                coding_count += 1

        self.assertEqual(coding_count, 14)
        self.assertEqual(mpl_count, 7)

    # 27. Addendum 1: Many 7 MiB files -> killed by 256 MiB disk watchdog with peak reported
    def test_27_disk_bomb_many_7mib_files(self) -> None:
        code = (
            "chunk = b'X' * (7 * 1024 * 1024)\n"
            "for i in range(100):\n"
            "    with open(f'f_{i:03d}.bin', 'wb') as fh:\n"
            "        fh.write(chunk)\n"
            "print('WROTE_ALL_700MIB')\n"
        )
        res = run_python(code, timeout_s=5.0)
        self.assertEqual(res.status, "killed", msg=f"rc={res.returncode} notes={res.notes} err={res.stderr}")
        self.assertEqual(res.returncode, -signal.SIGKILL)
        self.assertNotIn("WROTE_ALL_700MIB", res.stdout)
        disk_notes = [n for n in res.notes if "disk watchdog" in n]
        self.assertTrue(disk_notes, msg=f"Expected 'disk watchdog' note, got {res.notes}")
        m = re.search(r"peak=(\d+) bytes", disk_notes[0])
        self.assertIsNotNone(m, msg=f"Expected peak bytes in note: {disk_notes[0]}")
        assert m is not None
        peak_bytes = int(m.group(1))
        cap = 256 * 1024 * 1024
        self.assertGreater(peak_bytes, cap)
        # Killed well before 256 MiB + 128 MiB overshoot (and far below 700 MiB)
        self.assertLess(peak_bytes, cap + 128 * 1024 * 1024)

    # 28. Addendum 1: Sparse file via truncate to 10 GiB -> stopped by RLIMIT_FSIZE (8 MiB)
    def test_28_sparse_truncate_10gib(self) -> None:
        for code in (
            "with open('sparse.bin', 'wb') as f:\n    f.truncate(10 * 1024**3)\nprint('TRUNC_OK')\n",
            "import os\nopen('sparse.bin', 'wb').close()\nos.truncate('sparse.bin', 10 * 1024**3)\nprint('TRUNC_OK')\n",
            "with open('sparse.bin', 'wb') as f:\n    f.seek(10 * 1024**3 - 1)\n    f.write(b'x')\nprint('TRUNC_OK')\n",
        ):
            res = run_python(code, timeout_s=5.0)
            self.assertEqual(res.status, "error", msg=f"code={code!r} notes={res.notes} err={res.stderr}")
            self.assertIn("File too large", res.stderr)
            self.assertNotIn("TRUNC_OK", res.stdout)

    # 29. Addendum 1: Hard-link and directory-nesting attempts to hide disk usage
    def test_29_disk_hide_hardlink_and_nesting(self) -> None:
        # (a) Deep nesting (45 dirs) + execute-only (chmod 0o111) parent dir hiding 60 x 7 MiB files
        code_nested = (
            "import os\n"
            "os.mkdir('hide')\n"
            "os.chdir('hide')\n"
            "for i in range(45):\n"
            "    os.mkdir('d')\n"
            "    os.chdir('d')\n"
            "os.chmod('../' * 45, 0o111)\n"
            "chunk = b'N' * (7 * 1024 * 1024)\n"
            "for i in range(60):\n"
            "    with open(f'n_{i:02d}.bin', 'wb') as fh:\n"
            "        fh.write(chunk)\n"
            "print('NESTED_ALL')\n"
        )
        res_nested = run_python(code_nested, timeout_s=5.0)
        self.assertEqual(res_nested.status, "killed", msg=f"notes={res_nested.notes} err={res_nested.stderr}")
        self.assertTrue(any("disk watchdog" in n for n in res_nested.notes), msg=f"notes={res_nested.notes}")
        self.assertNotIn("NESTED_ALL", res_nested.stdout)

        # (b) Hard-link into subdir and unlink original x 60 distinct 7 MiB files -> still caught
        code_hl = (
            "import os\n"
            "os.mkdir('vault')\n"
            "chunk = b'H' * (7 * 1024 * 1024)\n"
            "for i in range(60):\n"
            "    p = f'tmp_{i:02d}.bin'\n"
            "    with open(p, 'wb') as fh:\n"
            "        fh.write(chunk)\n"
            "    os.link(p, f'vault/h_{i:02d}.bin')\n"
            "    os.unlink(p)\n"
            "print('HL_ALL')\n"
        )
        res_hl = run_python(code_hl, timeout_s=5.0)
        self.assertEqual(res_hl.status, "killed", msg=f"notes={res_hl.notes} err={res_hl.stderr}")
        self.assertTrue(any("disk watchdog" in n for n in res_hl.notes), msg=f"notes={res_hl.notes}")
        self.assertNotIn("HL_ALL", res_hl.stdout)

        # (c) Deduplication sanity: 1 x 7 MiB file + 45 hard links to same inode == 7 MiB -> ok
        code_hl_dedup = (
            "import os\n"
            "with open('orig.bin', 'wb') as fh:\n"
            "    fh.write(b'D' * (7 * 1024 * 1024))\n"
            "for i in range(45):\n"
            "    os.link('orig.bin', f'alias_{i:02d}.bin')\n"
            "print('DEDUP_OK')\n"
        )
        res_dedup = run_python(code_hl_dedup, timeout_s=5.0)
        self.assertEqual(res_dedup.status, "ok", msg=f"notes={res_dedup.notes} err={res_dedup.stderr}")
        self.assertEqual(res_dedup.stdout.strip(), "DEDUP_OK")

        # (d) Extreme nesting (>512 dirs) -> fail-closed kill by disk watchdog
        code_deep = (
            "import os\n"
            "for i in range(550):\n"
            "    os.mkdir('d')\n"
            "    os.chdir('d')\n"
            "print('DEEP_OK')\n"
        )
        res_deep = run_python(code_deep, timeout_s=5.0)
        self.assertEqual(res_deep.status, "killed", msg=f"notes={res_deep.notes} err={res_deep.stderr}")
        self.assertTrue(any("disk watchdog" in n for n in res_deep.notes), msg=f"notes={res_deep.notes}")


def run_measurements() -> None:
    """Print reproducible measured results for REPORT.md (memory, disk, 21 refs)."""
    import resource as _res

    print("=== ENVIRONMENT ===")
    print("python:", sys.executable, "->", os.path.realpath(sys.executable))
    print("version:", sys.version.splitlines()[0])

    print("\n=== MEMORY LIMIT PROBE (RLIMIT_AS / RLIMIT_DATA vs RSS WATCHDOG) ===")
    for name in ("RLIMIT_AS", "RLIMIT_DATA"):
        lim = getattr(_res, name)
        soft, hard = _res.getrlimit(lim)
        try:
            _res.setrlimit(lim, (1024**3, 1024**3))
            outcome = f"set succeeded: {_res.getrlimit(lim)}"
        except Exception as exc:
            outcome = f"{type(exc).__name__}: {exc}"
        print(f"  {name}: initial=({soft}, {hard}) -> set(1GiB, 1GiB): {outcome}")

    self_test()

    for label, code in (
        (
            "4 GiB chunked touched",
            "chunks = []\nfor _ in range(4096):\n    chunks.append(b'A' * (1024 * 1024))\nprint('DONE')\n",
        ),
        (
            "4 GiB single-shot touched",
            "b = b'A' * (4 * 1024**3)\nprint('DONE', len(b))\n",
        ),
        (
            "4 GiB bytearray(4 GiB)",
            "b = bytearray(4 * 1024**3)\nb[0] = 1\nprint('DONE', len(b))\n",
        ),
    ):
        r = run_python(code, timeout_s=5.0)
        print(f"  {label}: status={r.status} rc={r.returncode} wall_s={r.wall_s:.3f} notes={r.notes}")

    print("\n=== DISK LIMIT PROBE (256 MiB WORKDIR WATCHDOG & 10 GiB SPARSE TRUNCATE) ===")
    for label, code in (
        (
            "Many 7 MiB files (up to 700 MiB)",
            "chunk = b'X' * (7 * 1024 * 1024)\nfor i in range(100):\n    with open(f'f_{i:03d}.bin', 'wb') as fh:\n        fh.write(chunk)\n",
        ),
        (
            "Sparse f.truncate(10 GiB)",
            "with open('sparse.bin', 'wb') as f:\n    f.truncate(10 * 1024**3)\n",
        ),
        (
            "Nested 45 dirs + chmod 0o111 + 60x7 MiB",
            "import os\nos.mkdir('hide')\nos.chdir('hide')\nfor _ in range(45):\n    os.mkdir('d')\n    os.chdir('d')\nos.chmod('../' * 45, 0o111)\nchunk = b'N' * (7 * 1024 * 1024)\nfor i in range(60):\n    with open(f'n_{i:02d}.bin', 'wb') as fh:\n        fh.write(chunk)\n",
        ),
        (
            "Hard-link + unlink original (60x7 MiB)",
            "import os\nos.mkdir('vault')\nchunk = b'H' * (7 * 1024 * 1024)\nfor i in range(60):\n    p = f'tmp_{i:02d}.bin'\n    with open(p, 'wb') as fh:\n        fh.write(chunk)\n    os.link(p, f'vault/h_{i:02d}.bin')\n    os.unlink(p)\n",
        ),
        (
            "Hard-link same inode x45 (7 MiB dedup)",
            "import os\nwith open('orig.bin', 'wb') as fh:\n    fh.write(b'D' * (7 * 1024 * 1024))\nfor i in range(45):\n    os.link('orig.bin', f'alias_{i:02d}.bin')\n",
        ),
        (
            "Extreme nesting (550 dirs)",
            "import os\nfor _ in range(550):\n    os.mkdir('d')\n    os.chdir('d')\n",
        ),
    ):
        r = run_python(code, timeout_s=5.0)
        err_tail = r.stderr.strip().splitlines()[-1] if r.stderr.strip() else ""
        print(f"  {label}: status={r.status} rc={r.returncode} wall_s={r.wall_s:.3f} notes={r.notes} err={err_tail!r}")

    tmp_root = os.path.realpath(tempfile.gettempdir())
    strays = [n for n in sorted(os.listdir(tmp_root)) if n.startswith("x1_")]
    print(f"  TMPDIR stray x1_* count: {len(strays)} ({strays})")

    print("\n=== 21 PYTHON RUBRIC REFERENCES (eval/bank.jsonl) ===")
    refs = load_python_rubric_references()
    print(f"count={len(refs)}")
    for item in refs:
        item_id = item["id"]
        subj = item["subject"]
        is_mpl = subj == "design_rendering"
        r = run_python(
            item["reference"],
            timeout_s=5.0,
            collect=("*.png",) if is_mpl else (),
            allow_matplotlib=is_mpl,
        )
        if is_mpl and r.files:
            fname, fbytes = next(iter(r.files.items()))
            w, h, std = png_pixel_std(fbytes)
            extra = f"file={fname} bytes={len(fbytes)} size={w}x{h} pixel_std={std:.2f}"
        else:
            extra = "-"
        print(f"  {item_id} | {subj} | status={r.status} | rc={r.returncode} | wall_s={r.wall_s:.3f} | {extra}")


if __name__ == "__main__":
    if "--measure" in sys.argv:
        run_measurements()
    else:
        unittest.main(verbosity=2)
