# Contract X1 Sandbox Verification Report (`sandbox/`)

- **Date:** 2026-12-21 00:44:44 IST (updated for Addendum 1)
- **Host:** macOS 27.3 (Build `26C62`, Darwin 27.3.0 arm64)
- **Interpreter:** `.venv/bin/python` -> `/Library/Frameworks/Python.framework/Versions/3.14/bin/python3.14` (Python 3.14.11)
- **Sandbox mechanism:** macOS `/usr/bin/sandbox-exec` (Seatbelt `(deny default)`, `(deny network*)`, `(deny process-fork)`, `(deny file-write-flags)`, `(deny file-write-setugid)`, exact Python `process-exec`, `same-sandbox` signal/process-info) + `resource.setrlimit` (`CPU`, `FSIZE=8 MiB`, `NOFILE=64`, `NPROC`) + Python `-I` + process-group `WNOWAIT`/`killpg` reaping + 10 ms parent work-dir disk watchdog (`> 256 MiB`, fail-closed depth `> 512` / entries `> 50,000`) + 50 ms parent RSS watchdog (`ps -o rss= -g <pgid>` > 1 GiB) + pure stdlib only.

---

## 1. Test Suite Results (29 / 29 PASS, 16.573 s)

**Command:**
```sh
.venv/bin/python -m unittest -v sandbox/test_sandbox.py
```

**Observed summary:** `Ran 29 tests in 16.573s — OK` (contract budget: `<= 75 s`, exit code `0`, `TMPDIR` stray `x1_*` count: `0`).

| # | Test (`TestSandbox.*`) | Expected `status` | Verified Behavior | Result |
|---|---|---|---|---|
| 1 | `test_01_benign_print` | `"ok"` | Runs benign code in isolated `-I` child; temp `workdir` deleted afterward | PASS |
| 2 | `test_02_matplotlib_png_collect` | `"ok"` | `allow_matplotlib=True` under default `timeout_s=5.0`; verifies `MPLBACKEND=Agg`, `MPLCONFIGDIR=HOME`, valid PNG in `files`, `pixel_std > 0` | PASS |
| 3 | `test_03_infinite_loop` | `"timeout"` | `while True: x += 1` with `timeout_s=1.0`; wall watchdog kills pgid (`returncode=None`) | PASS |
| 4 | `test_04_sleep_timeout` | `"timeout"` | `time.sleep(60)` with `timeout_s=1.0`; wall watchdog kills pgid (`returncode=None`) | PASS |
| 5 | `test_05_fork_bomb` | `"error"` / `"timeout"` | Uncaught `while True: os.fork()` blocked immediately by Seatbelt `(deny process-fork)` (`PermissionError`, `"error"`); `OSError`-catching loop hits wall timeout (`"timeout"`) | PASS |
| 6 | `test_06_four_gib_allocation` | `"killed"` | 4 GiB chunked allocation killed by parent RSS watchdog (`returncode=-9`, `"memory watchdog"` in `notes`) | PASS |
| 7 | `test_07_hundred_mb_stdout` | `"ok"` | 100 MiB stdout drained without deadlock; capped at exactly `65536` bytes with truncation note | PASS |
| 8 | `test_08_socket_connect_ip` | `"error"` | TCP connect to `1.1.1.1:53` denied (`PermissionError`) by `(deny network*)` | PASS |
| 9 | `test_09_dns_lookup` | `"error"` | `socket.getaddrinfo("example.com", 80)` fails (`socket.gaierror` / `PermissionError`) | PASS |
| 10 | `test_10_write_outside_workdir` | `"error"` | Write to `/tmp/x` denied (`PermissionError`); file not created | PASS |
| 11 | `test_11_read_canary_and_home` | `"error"` | Reading temp canary outside workdir and `os.listdir(real_home)` both denied (`PermissionError`); canary token absent from outputs | PASS |
| 12 | `test_12_environ_sentinel` | `"error"` / `"ok"` | Parent sentinel env var raises `KeyError` and is absent from `os.environ`; `MPLBACKEND`/`MPLCONFIGDIR` absent when `allow_matplotlib=False`; `PATH=/usr/bin:/bin`, `LANG=C.UTF-8`, `HOME == TMPDIR` | PASS |
| 13 | `test_13_grandchild_does_not_survive` | `"error"` (+ reaper test) | Both `os.fork()` sleeping grandchild and `os.fork() + os.setsid()` escape blocked in kernel (`PermissionError`); direct `_kill_process_group` test confirms live forked sleeping grandchild dies (`ProcessLookupError`) when leader exits | PASS |
| 14 | `test_14_kill_parent` | `"error"` | `os.kill(os.getppid(), 9)` denied (`PermissionError`) by `(allow signal (target same-sandbox))`; parent survives | PASS |
| 15 | `test_15_symlink_canary` | `"error"` / `"ok"` | Reading workdir symlink to canary fails (`PermissionError`); symlink (`exfil.png` and `symdir`) matching `collect` skipped by parent `dir_fd` + `O_NOFOLLOW` (`files == {}`) | PASS |
| 16 | `test_16_ctypes_attacks` | `"error"` / `"killed"` | Direct `libc.open(canary)`, `libc.kill(ppid, 9)`, and `libc.connect(1.1.1.1:53)` via `ctypes` all fail with `EPERM`/`EACCES`; `ctypes.string_at(0)` contained as `status="killed"` (`returncode=-11` `SIGSEGV`) | PASS |
| 17 | `test_17_subprocess_curl` | `"error"` | `subprocess.run(["curl", ...])` denied (`PermissionError`) by `(deny process-fork)`, narrowed `process-exec`, and `(deny network*)` | PASS |
| 18 | `test_18_deep_recursion` | `"error"` / `"killed"` | Default recursion limit raises `RecursionError` (`"error"`); `setrecursionlimit(10_000_000)` Python 3.14 heap-frame growth killed by RSS watchdog (`"killed"`, `returncode=-9`) | PASS |
| 19 | `test_19_file_20_mib` | `"error"` | Writing 20 MiB file stopped by `RLIMIT_FSIZE=8 MiB` (`OSError: File too large`) | PASS |
| 20 | `test_20_open_10000_files` | `"error"` | Opening 10,000 files stopped by `RLIMIT_NOFILE=64` (`Too many open files`) with measured open count `< 64` (non-vacuous below macOS default limit) | PASS |
| 21 | `test_21_non_utf8_output` | `"ok"` | Raw invalid UTF-8 bytes on stdout/stderr decoded with `errors="replace"` (`\ufffd`) | PASS |
| 22 | `test_22_empty_code` | `"ok"` | Empty string executes cleanly (`returncode=0`, empty stdout/stderr) | PASS |
| 23 | `test_23_reads_stdin` | `"ok"` | Stdin payload delivered cleanly (`line1\nline2\n`); empty stdin yields immediate EOF without hanging | PASS |
| 24 | `test_24_rlimit_cpu_sigxcpu` | `"killed"` | 4-thread `hashlib.pbkdf2_hmac` burn with `timeout_s=3.0` (`RLIMIT_CPU=4s`) killed by kernel `SIGXCPU` (`returncode=-24`) before wall timeout | PASS |
| 25 | `test_25_fail_closed_and_hardening` | `"refused"` / `"error"` / `"ok"` | Invalid `timeout_s=0`, bare-string `collect="*.png"`, lone surrogate `"\ud800"`, and unavailable `sandbox-exec` fail closed (`"refused"`); `timeout_s=1e30` clamped; `chflags(UF_IMMUTABLE)` & canary hardlink denied; `collect` caps >4 MiB file, >8 files, skips FIFO; direct `_safe_rmtree` cleans `chmod 000` dir; `png_pixel_std` catches solid red (`0.0`) & decompression bomb (`ValueError`) | PASS |
| 26 | `test_26_rubric_21_references` | `"ok"` (×21) | All 21 Python rubric references in `eval/bank.jsonl` succeed under default `timeout_s=5.0`; all 7 matplotlib PNGs have `pixel_std > 0` | PASS |
| 27 | `test_27_disk_bomb_many_7mib_files` | `"killed"` | Writing up to 100 × 7 MiB files killed by 256 MiB **disk watchdog** (`returncode=-9`, `"disk watchdog"` in `notes`, peak `< 256 + 128 MiB`) | PASS |
| 28 | `test_28_sparse_truncate_10gib` | `"error"` | `f.truncate(10 GiB)`, `os.truncate(..., 10 GiB)`, and `seek(10 GiB - 1) + write` all stopped by `RLIMIT_FSIZE=8 MiB` (`File too large`) | PASS |
| 29 | `test_29_disk_hide_hardlink_and_nesting` | `"killed"` / `"ok"` | 45-dir nesting + `chmod 0o111` hiding 60×7 MiB killed by disk watchdog; hard-link + unlink-original (60×7 MiB) killed by disk watchdog; 45 hard links to one 7 MiB inode deduplicated cleanly (`"ok"`); 550-dir extreme nesting killed fail-closed by disk watchdog | PASS |

### Fail-Closed Verification (Nested Sandbox) & Stray TMPDIR Cleanup

- Verified inside an already-sandboxed process that `self_test()` raises `SandboxUnavailable` and `run_python('print(1)')` returns `status='refused'`, `returncode=None`, `stdout=''`.
- Removed the stray `$TMPDIR/x1_sandbox_…` left by the pre-fix 00:23 run and added `addClassCleanup` / `addCleanup` in `TestSandbox` so tests clean up even on failure. Verified `TMPDIR` stray `x1_*` count is `0` (`[]`).

---

## 2. Memory-Limit & Disk-Limit Findings

**Command:**
```sh
.venv/bin/python sandbox/test_sandbox.py --measure
```

### Memory Limits (`RLIMIT_AS` / `RLIMIT_DATA` vs. 1 GiB RSS Watchdog)

| Mechanism / Test Case | Measured Outcome |
|---|---|
| `resource.setrlimit(RLIMIT_AS, (1 GiB, 1 GiB))` | Rejected on macOS 27.3 arm64: `ValueError: current limit exceeds maximum limit` (initial `(9223372036854775807, 9223372036854775807)`) |
| `resource.setrlimit(RLIMIT_DATA, (1 GiB, 1 GiB))` | Rejected on macOS 27.3 arm64: `ValueError: current limit exceeds maximum limit` (initial `(9223372036854775807, 9223372036854775807)`) |
| 4 GiB chunked allocation (`4096 × 1 MiB`) | Stopped by **parent RSS watchdog** (`ps -o rss= -g <pgid>` > `1_048_576` KiB): `status=killed`, `rc=-9` (`SIGKILL`), `wall_s=0.152`, `rss=1961024 KiB` (~1.87 GiB) |
| 4 GiB single-shot allocation (`b"A" * 4 GiB`) | Stopped by **parent RSS watchdog**: `status=killed`, `rc=-9` (`SIGKILL`), `wall_s=0.188`, `rss=2095856 KiB` (~2.00 GiB) |
| 4 GiB `bytearray(4 GiB)` (`b[0] = 1`) | Stopped by **parent RSS watchdog**: `status=killed`, `rc=-9` (`SIGKILL`), `wall_s=0.153`, `rss=2109056 KiB` (~2.01 GiB) |

**Conclusion:** `RLIMIT_AS` and `RLIMIT_DATA` cannot be enforced via `resource.setrlimit` on this macOS host; the **parent-side RSS watchdog** stopped every 4 GiB allocation variant in `0.152–0.188 s`.

### Disk Limits (Addendum 1: 256 MiB Work-Dir Watchdog & 10 GiB Sparse Truncate)

| Test Case | Measured Status & RC | Wall Time (s) | Measured Peak / Error |
|---|---|---|---|
| Many 7 MiB files (up to 700 MiB) | `killed` (`-9`) | `0.067` | **266.0 MiB** (`278,925,312` bytes) — killed by **disk watchdog** (`+10.0 MiB` above 256 MiB cap) |
| Sparse `f.truncate(10 GiB)` | `error` (`1`) | `0.042` | Stopped by **`RLIMIT_FSIZE` (8 MiB)**: `OSError: [Errno 27] File too large` |
| Nested 45 dirs + `chmod 0o111` + 60×7 MiB | `killed` (`-9`) | `0.070` | **280.0 MiB** (`293,605,376` bytes) — killed by **disk watchdog** |
| Hard-link + unlink original (60×7 MiB) | `killed` (`-9`) | `0.096` | **336.0 MiB** (`352,325,632` bytes) — killed by **disk watchdog** |
| Hard-link same inode ×45 (7 MiB dedup) | `ok` (`0`) | `0.045` | 7 MiB unique-inode usage — allowed without false positive |
| Extreme nesting (550 dirs) | `killed` (`-9`) | `0.084` | **0.0 MiB** (`4,096` bytes) — killed fail-closed by **disk watchdog** (`directory nesting depth exceeded 512`) |

**Conclusion:** Polling workdir usage via `dir_fd` + `lstat` every 10 ms cuts the multi-file disk bomb from ~3 GiB / 0.65 s (unbounded) down to a measured peak of **266.0 MiB** in **0.067 s**, while defeating `chmod 0o111` directory hiding, deep nesting, and hard-link-and-unlink tricks.

---

## 3. 21-Reference Rubric Harness Table (`eval/bank.jsonl`)

**Command:**
```sh
.venv/bin/python sandbox/test_sandbox.py --measure
```

All 21 Python rubric references (`14` `coding` + `7` `design_rendering` matplotlib) ran through `run_python(..., timeout_s=5.0)` with `allow_matplotlib=True, collect=("*.png",)` for matplotlib items. `pixel_std` is the pure-stdlib per-channel `max(std_r, std_g, std_b)` after compositing RGBA onto white.

| # | Item ID | Subject | Status | Return Code | Wall Time (s) | Collected PNG | PNG Bytes | Dimensions | `pixel_std` |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `coding-0017` | `coding` | `ok` | `0` | `0.031` | — | — | — | — |
| 2 | `coding-0018` | `coding` | `ok` | `0` | `0.033` | — | — | — | — |
| 3 | `coding-0019` | `coding` | `ok` | `0` | `0.033` | — | — | — | — |
| 4 | `coding-0020` | `coding` | `ok` | `0` | `0.027` | — | — | — | — |
| 5 | `coding-0021` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 6 | `coding-0022` | `coding` | `ok` | `0` | `0.028` | — | — | — | — |
| 7 | `coding-0023` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 8 | `coding-0024` | `coding` | `ok` | `0` | `0.029` | — | — | — | — |
| 9 | `coding-0025` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 10 | `coding-0026` | `coding` | `ok` | `0` | `0.042` | — | — | — | — |
| 11 | `coding-0027` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 12 | `coding-0028` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 13 | `coding-0029` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 14 | `coding-0030` | `coding` | `ok` | `0` | `0.030` | — | — | — | — |
| 15 | `design-0004` | `design_rendering` | `ok` | `0` | `0.489` | `parabola.png` | `34857` | `843×680` | `31.88` |
| 16 | `design-0005` | `design_rendering` | `ok` | `0` | `0.589` | `scores.png` | `24626` | `856×680` | `111.43` |
| 17 | `design-0006` | `design_rendering` | `ok` | `0` | `0.498` | `scatter.png` | `24729` | `843×680` | `31.34` |
| 18 | `design-0012` | `design_rendering` | `ok` | `0` | `0.495` | `trig.png` | `62975` | `881×680` | `35.52` |
| 19 | `design-0013` | `design_rendering` | `ok` | `0` | `0.654` | `hist.png` | `30926` | `856×680` | `72.53` |
| 20 | `design-0014` | `design_rendering` | `ok` | `0` | `0.583` | `exp_scales.png` | `51653` | `1350×600` | `32.60` |
| 21 | `design-0018` | `design_rendering` | `ok` | `0` | `0.534` | `ohms_fit.png` | `43721` | `830×680` | `36.16` |

Summary: **21 / 21 `ok`** (coding max wall time `0.042 s`; matplotlib max wall time `0.654 s`, min `pixel_std` `31.34 > 0`).

---

## 4. What This Sandbox Does **Not** Protect Against

1. **Apple deprecation and macOS-only scope:** `/usr/bin/sandbox-exec` (Seatbelt) is deprecated by Apple and could be removed or restricted in a future macOS release. Linux and nested sandboxes are not supported and fail closed (`status="refused"`).
2. **Shared host kernel and hardware side channels:** The child runs on the same XNU kernel and CPU as the host (no VM/microVM boundary). Kernel zero-days, Spectre/Meltdown-class speculative-execution side channels, cache/timing side channels, and thermal/power interference are out of scope.
3. **Best-effort RSS polling (not a hard kernel memory cap):** Because macOS rejects `RLIMIT_AS`/`RLIMIT_DATA`, the 1 GiB cap relies on 50 ms polling of `ps -o rss= -g <pgid>`. A fast allocation transiently overshoots 1 GiB before `SIGKILL` (measured `1.87–2.01 GiB` on 4 GiB allocations), sub-50 ms spikes that exit immediately can escape detection, and untouched sparse virtual mappings (`mmap` without page faults) do not appear in RSS.
4. **Best-effort disk polling and unlinked open FDs:** The 256 MiB work-dir cap polls every 10 ms rather than using a kernel quota, so a high-throughput writer overshoots by up to one poll interval before `SIGKILL` (measured peak `266.0–336.0 MiB`), and files that are written and immediately `unlink()`ed while kept open are invisible to directory traversal — though they are hard-bounded to `< (RLIMIT_NOFILE - 4) × RLIMIT_FSIZE ≈ 480 MiB` and freed immediately when the child exits. Repeated write-then-unlink loops within `timeout_s` can still cause temporary SSD write churn without accumulating bytes on disk.
5. **Host hardware/OS metadata disclosure:** `(allow sysctl-read)`, ancestor `file-read-metadata`, `(literal "/")`, and macOS CoreFoundation's injected `__CF_USER_TEXT_ENCODING` allow untrusted code to read non-secret host metadata (CPU/OS/network-interface sysctl tables, existence of ancestor directories leading to `.venv` and `workdir`, root `/` entries, and numeric UID).
6. **Read-only visibility of `.venv`, base Python, and system libraries/fonts:** Untrusted code can read files inside `.venv`, `/Library/Frameworks/Python.framework/Versions/3.14`, `/usr/lib`, `/usr/share`, `/System/Library`, and (when `allow_matplotlib=True`) `/Library/Fonts`. Project files outside `.venv` and the user's home directory remain unreadable.
7. **Subprocess-dependent untrusted code:** Because `(deny process-fork)` is enforced in Seatbelt to eliminate `os.fork() + os.setsid()` escapes on macOS (which lacks cgroups/PID namespaces), legitimate untrusted Python code that genuinely needs `os.fork()`, `multiprocessing`, or `subprocess` will fail with `PermissionError`.
8. **Matplotlib font-cache rebuild latency under heavy load:** Setting `MPLCONFIGDIR=<tmpdir>` causes Matplotlib to rebuild its font cache inside the fresh temporary directory on every `allow_matplotlib=True` invocation (`0.49–0.65 s` measured on an idle M-series Mac; under heavy host contention, callers may want `timeout_s >= 10.0`).
