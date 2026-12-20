# Contract X1 Decisions Log (`sandbox/`)

Recorded in chronological order during design and implementation on 2026-12-21 (macOS 27.3, Darwin 27.3.0 arm64, Python 3.14 `.venv`).

---

## X1-D1: Default-deny macOS Seatbelt profile; fail-closed on unsupported platforms

- **Decision:** Enforce OS-level network, filesystem, signal, and process-exec isolation via `/usr/bin/sandbox-exec` using a `(deny default)` Seatbelt profile. On non-macOS systems (including Linux) or whenever `/usr/bin/sandbox-exec` is absent or `sandbox_apply` fails (for example, inside an already-sandboxed process), `self_test()` raises `SandboxUnavailable` and `run_python()` returns `status="refused"` without executing any code.
- **Why:** Default-deny prevents accidental leakage from newly created paths (such as temp canary directories outside `workdir` or project files outside `.venv`). Failing closed strictly satisfies Requirements 2 and 36 ("never fall back silently").

## X1-D2: Minimal Seatbelt filesystem, exec, and signal allowlist

- **Decision:** Inside `(deny default)`:
  - `(deny network*)` explicitly blocks all sockets (IPv4/IPv6/Unix/DNS).
  - `(allow file-read* ...)` permits only `(literal "/")`, the resolved temporary `workdir`, the resolved `.venv` directory, the resolved base Python framework (`Path(realpath(.venv/bin/python)).parent.parent`), `/usr/lib`, `/usr/share`, `/System/Library`, `/System/Volumes/Preboot/Cryptexes`, `/System/Cryptexes`, `/private/etc/localtime`, `/private/var/db/timezone`, `/dev/{urandom,random,null,zero,dtracehelper}`, plus `/Library/Fonts` only when `allow_matplotlib=True`.
  - `(allow file-read-metadata ...)` is restricted to exact ancestor directories of the allowed paths plus those allowed subtrees — NOT blanket `(allow file-read-metadata)`.
  - `(allow file-write* ...)` permits only the resolved `workdir` and `/dev/null`.
  - `(allow process-exec ...)` permits only `.venv/bin/python`, its resolved target, and the Python framework directory — blocking arbitrary external binaries such as `curl`, `osascript`, or `security`.
  - `(allow signal (target same-sandbox))` and `(allow process-info* (target same-sandbox))` prevent the child from signaling (`os.kill(os.getppid(), 9)`) or inspecting processes outside its own sandbox.
- **Why:** Empirical testing on macOS 27.3 arm64 showed Python 3.14 / `dyld` aborts (`SIGABRT`, `-6`) without `(literal "/")` and `file-map-executable` on system libraries/Cryptexes, and needs no `mach-lookup` rules at all. Restricting `file-read-metadata` denies even `os.stat()` probing of `~` or canary paths.

## X1-D3: Memory limit via parent-side RSS watchdog (macOS `RLIMIT_AS`/`RLIMIT_DATA` rejected)

- **Decision:** Do not rely on `RLIMIT_AS` or `RLIMIT_DATA` on macOS. Instead, run a parent-side memory watchdog polling `ps -o rss= -g <pgid>` (falling back to `ps -o rss= -p <pid>`) every 50 ms; if aggregate resident memory exceeds 1 GiB (`1_048_576` KiB), immediately kill the process group with `SIGKILL` and return `status="killed"` with the measured RSS in `notes`.
- **Why:** Direct measurement on this Mac showed `resource.setrlimit(RLIMIT_AS, ...)` and `resource.setrlimit(RLIMIT_DATA, ...)` both fail with `ValueError: current limit exceeds maximum limit` (kernel `EINVAL`) for all tested sizes (1 GiB–16 GiB) and even when keeping `hard = RLIM_INFINITY`. Polling `ps -o rss= -g <pgid>` caught both chunked and single-shot 4 GiB touched allocations in ~0.15–0.16 s at ~1.3–1.4 GiB RSS and tracks memory across any forked children in the same process group.

## X1-D4: `RLIMIT_NPROC` headroom relative to current UID process count + unconditional `killpg` on exit

- **Decision:** Set `RLIMIT_NPROC` in `preexec_fn` to `(limit, limit)` where `limit = min(hard, current_uid_procs + 16)` (counted read-only via `ps -u <uid> -o pid=`; if counting fails, fail closed). Allow `(allow process-fork)` in Seatbelt, run the child with `start_new_session=True`, and **always** call `os.killpg(pgid, signal.SIGKILL)` (in a short retry loop until `ESRCH`) in `run_python`'s `finally` block — on normal exit as well as on timeout or OOM.
- **Why:** On macOS, `RLIMIT_NPROC` is enforced per-UID across all user processes (~555 active on this desktop). A fixed low cap like 64 would block every `fork()` immediately and prevent testing Requirement 6's grandchild-survival cleanup (`code that forks a sleeping grandchild and exits`). A +16 headroom caps any fork bomb at <=16 harmless processes (immediately reaped via `killpg`), while allowing the grandchild test to spawn a real sleeping grandchild and prove `killpg` terminates it upon child exit. Only the `Popen` handle's own `pgid` (`proc.pid`) is ever signaled — never PIDs parsed from `ps`.

## X1-D5: `RLIMIT_CPU` placed strictly above wall-clock `timeout_s` to avoid flaky status races

- **Decision:** Set `RLIMIT_CPU` to `(cpu_soft, cpu_hard)` where `cpu_soft = max(1, math.ceil(timeout_s) + 1)` and `cpu_hard = cpu_soft + 1`. Keep `RLIMIT_FSIZE = (8 MiB, 8 MiB)` and `RLIMIT_NOFILE = (64, 64)`.
- **Why:** Setting `RLIMIT_CPU == timeout_s` creates a race condition for single-threaded infinite loops between wall timeout (`"timeout"`) and `SIGXCPU` (`"killed"`). With `cpu_soft = ceil(timeout_s) + 1`, single-threaded infinite loops deterministically hit wall timeout (`"timeout"`), while multi-threaded GIL-releasing CPU burns (e.g., 4 threads calling `hashlib.pbkdf2_hmac`) burn >`cpu_soft` CPU seconds well before `timeout_s` wall seconds and deterministically trigger `SIGXCPU` (`returncode=-24`, `"killed"`).

## X1-D6: Non-blocking stream draining with 64 KiB cap and deadlock-free stdin delivery

- **Decision:** Drain `stdout` and `stderr` concurrently on two dedicated daemon threads reading 8 KiB chunks. Keep at most `65_536` bytes per stream and continue reading and discarding any remaining bytes (counting discarded bytes and recording truncation in `notes`). Decode with `.decode("utf-8", errors="replace")`. Pass `stdin=subprocess.DEVNULL` when `stdin == ""`; otherwise write UTF-8 bytes on a dedicated daemon thread and close the pipe (ignoring `BrokenPipeError`/`OSError`).
- **Why:** Prevents pipe-buffer deadlocks and caps parent memory at O(64 KiB) even when untrusted code writes 100 MB+ to stdout/stderr.

## X1-D7: Symlink-safe, FIFO-safe `collect` extraction and chmod-resilient cleanup

- **Decision:** Write untrusted code to `_sandbox_entry.py` inside the fresh temp `workdir` (mode `0o400`) and exclude `_sandbox_entry.py` from `collect` results. When collecting files matching `collect` globs:
  - Walk `workdir` without following symlinks (`os.scandir`, rejecting any directory or file where `is_symlink()` is True and logging a note).
  - Match POSIX-normalized relative paths via `fnmatch.fnmatchcase`.
  - Open candidates with `os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)` and verify `stat.S_ISREG(os.fstat(fd).st_mode)` (defeats symlink exfiltration via the unsandboxed parent and FIFO blocking DoS).
  - Read at most `4 * 1024 * 1024 + 1` bytes per file; truncate to 4 MiB with a note if larger.
  - Sort candidate relative paths lexicographically and collect at most 8 files, recording a note if additional files matched.
  - Clean up `workdir` in `finally` using a chmod-repairing error handler (skipping symlinks) so `chmod 000` inside `workdir` cannot leak temp dirs.
- **Why:** Without `O_NOFOLLOW` and `S_ISREG` in the parent, untrusted code could create `os.symlink(canary, "leak.png")` or `os.mkfifo("hang.png")` and exploit the unsandboxed parent during file collection.

## X1-D8: Compound live `self_test()` with fail-closed caching

- **Decision:** `self_test()` verifies platform (`darwin`), `/usr/bin/sandbox-exec`, `.venv/bin/python`, `/bin/ps`, and executes a single compound probe inside the real sandbox using a temporary canary file outside `workdir`. The probe verifies: isolated mode (`-I`), distinct PID and own process group, IPv4 socket denial (`PermissionError`), DNS lookup failure, write denial outside `workdir`, canary read denial, user home directory listing denial, symlink-to-canary read denial, minimal environment (only `PATH`, `HOME`, `TMPDIR`, `LANG`, plus macOS CoreFoundation's `__CF_USER_TEXT_ENCODING`), `os.kill(os.getppid(), 0)` denial (`PermissionError`), and finite `RLIMIT_CPU`/`RLIMIT_FSIZE`/`RLIMIT_NOFILE`/`RLIMIT_NPROC`. `run_python()` calls `self_test()` lazily under a lock on first use and returns `status="refused"` if it fails.
- **Why:** Guarantees isolation is actively working right now on this host in ~0.08 s before running any untrusted code, while failing closed if the environment changes or runs inside an incompatible nested sandbox.

## X1-D9: Exact `Result.status` and `Result.returncode` semantics

- **Decision:**
  - `"refused"` (`returncode=None`): `self_test()` failed, or invalid arguments (e.g., `timeout_s <= 0` or non-finite).
  - `"timeout"` (`returncode=None`): wall-clock `timeout_s` expired and process group was killed.
  - `"killed"` (`returncode=-sig`, e.g., `-9`, `-11`, `-24`): process group killed by memory watchdog or child terminated by a signal.
  - `"ok"` (`returncode=0`): child exited normally with code 0.
  - `"error"` (`returncode > 0`): child exited with non-zero exit code (Python exception, `sys.exit(n)`, etc.).
- **Why:** Clean, unambiguous separation between normal errors, timeouts, signal/OOM kills, and sandbox refusal, matching `Result.returncode: int | None`.

## X1-D10: Pure standard-library implementation and pure-stdlib PNG pixel std check

- **Decision:** `sandbox/run.py`, `sandbox/__init__.py`, and `sandbox/test_sandbox.py` use only the Python standard library (plus `/usr/bin/sandbox-exec` and `/bin/ps`). For checking that matplotlib outputs are non-blank PNGs (pixel standard deviation > 0) in `test_sandbox.py` and the rubric check, decode PNG `IHDR`/`IDAT` chunks using stdlib `struct` and `zlib` (implementing PNG scanline unfiltering for filter types 0–4, alpha-compositing onto white, per-channel standard deviation `max(std_r, std_g, std_b)` so solid non-gray images report `0.0`, and a 64 MiB `zlib.decompressobj` decompression-bomb cap).
- **Why:** Strictly adheres to "Use only the Python standard library" without importing `PIL` or `numpy` in the sandbox harness itself, while preventing decompression-bomb DoS and solid-color/alpha false positives.

## X1-D11: Deny `process-fork` in Seatbelt (superseding X1-D4's `allow process-fork`) to close `os.fork() + os.setsid()` escape

- **Decision:** Replace `(allow process-fork)` with `(deny process-fork)` in the Seatbelt profile, while retaining `RLIMIT_NPROC` (`uid_procs + 16`), `start_new_session=True`, and `os.killpg(pgid, SIGKILL)` as defense-in-depth. Verify BOTH layers in `test_13`: (a) untrusted code attempting `os.fork()` or `os.fork() + os.setsid()` fails in the kernel with `PermissionError` (zero grandchildren can be created or escape), and (b) `_kill_process_group(pgid)` directly reaps a live forked sleeping grandchild whose leader exited.
- **Why:** Two-track review identified a Critical escape on macOS (which lacks cgroups, PID namespaces, and `PR_SET_CHILD_SUBREAPER`): when `process-fork` was allowed, a 3-line adversarial script (`os.fork()` + `os.setsid()`) detached into a new PGID, escaping both `_kill_process_group(pgid)` and `ps -o rss= -g <pgid>` (bypassing both timeout cleanup and the 1 GiB RSS watchdog). Empirical testing confirmed neither `numpy`/`matplotlib` nor any of the 21 rubric references require `fork()`.

## X1-D12: Deny `file-write-flags`/`file-write-setugid` and harden parent `dir_fd` traversal

- **Decision:** Add `(deny file-write-flags)` and `(deny file-write-setugid)` after `(allow file-write* ...)` in Seatbelt, and rewrite both `_collect_files()` and `_safe_rmtree()` as pure iterative `dir_fd` traversals (`O_RDONLY | O_DIRECTORY | O_NOFOLLOW` for subdirectories, `O_RDONLY | O_NOFOLLOW | O_NONBLOCK` + `S_ISREG` for files, `fchflags`/`fchmod` for cleanup), with depth (32) and entry (10,000) caps.
- **Why:** Eliminates symlink TOCTOU on intermediate directories during parent collection/cleanup, blocks `os.chflags(..., stat.UF_IMMUTABLE)` undeletable-workdir DoS, handles `>PATH_MAX` locked directory trees, and avoids `shutil.rmtree` `onexc` callback failures on Python 3.14.

## X1-D13: Zero-PID-reuse `WNOWAIT` reaping, narrowed `process-exec`, and strict input/rlimit validation

- **Decision:**
  - Detect child exit via `os.waitid(P_PID, pid, WEXITED | WNOWAIT | WNOHANG)` so the kernel keeps `proc.pid` reserved while `_kill_process_group(pgid)` executes, then set `pgid = -1` before `proc.wait()` reaps the zombie.
  - Validate `py_base_real` is not an overly broad root (`/`, `/usr`, `/usr/local`, `/opt/homebrew`, `/opt`, or `~`/ancestor of `~`), and narrow `process-exec` from `(subpath py_base_real)` to exact Python executable literals (`py_real`, `venv_py_abs`, and `Python.app/Contents/MacOS/Python`).
  - Serialize `subprocess.Popen(..., preexec_fn=...)` under `_spawn_lock`, guard `_BoundedPipeReader` with a lock (`snapshot()`), and refuse bare string/bytes `collect`, invalid UTF-8 surrogates, and overflow-prone `RLIMIT_CPU` values cleanly as `status="refused"` (or clamped `RLIMIT_CPU`).
  - Strengthen `self_test()` to require `ps -g` directly (no silent fallback to `-p`) and verify both soft and hard bounds for all four rlimits (`CPU`, `FSIZE`, `NOFILE`, `NPROC`).
- **Why:** Closes every High and Medium finding from the two-track Literal + Intent review before handoff to Rook.

## X1-D14: 256 MiB total work-dir disk watchdog in the parent poll loop (Addendum 1)

- **Decision:** Add a parent-side work-dir disk watchdog capping total workdir usage at **256 MiB** (`268_435_456` bytes), running in the same monitor loop as the RSS watchdog:
  - Poll workdir disk usage every **10 ms** (`_DISK_POLL_S = 0.01`) while keeping `ps -o rss= -g <pgid>` RSS polling at **50 ms** (`_RSS_POLL_S = 0.05`). Because scanning a small directory via `dir_fd` + `os.lstat` takes `< 0.2 ms` (vs `~8 ms` for spawning `/bin/ps`), 10 ms disk polling sharply limits write overshoot on fast Apple Silicon SSDs/page caches without adding noticeable CPU overhead.
  - Traverse `workdir_real` iteratively via `dir_fd` (`O_RDONLY | O_DIRECTORY | O_NOFOLLOW`), never following symlinks, deduplicating hard links by `(st.st_dev, st.st_ino)`, and summing `max(st.st_size, st.st_blocks * 512)` per unique inode (counting both logical size and preallocated blocks).
  - If a subdirectory inside `workdir_real` is unreadable (`chmod 0o000` / `0o111`), repair its mode to `0o700` via `dir_fd` (`os.chmod(name, 0o700, dir_fd=dfd)`) so untrusted code cannot hide files in execute-only or locked subdirectories; if still unreadable, fail closed as a disk watchdog violation.
  - Fail closed as a disk watchdog violation if directory nesting depth exceeds `512` or total scanned entries exceed `50_000` (preventing evasion behind extreme nesting or dentry floods).
  - Stop scanning and call `_kill_process_group(pgid)` immediately once total bytes exceed 256 MiB, then measure exact post-kill peak bytes after `proc.wait()` (before `_safe_rmtree`) and report `status="killed"`, `returncode=-9`, and a `"disk watchdog"` note containing the exact measured peak bytes.
  - Also run one post-exit check before returning `"ok"` so a sub-10 ms burst exceeding 256 MiB or depth/entry limits cannot exit cleanly before the first poll.
- **Why:** macOS provides no lightweight per-directory non-root hard quota syscall (APFS volume quotas require `diskutil`/`hdiutil` disk-image mounts, which add ~1 s overhead and mount-leak risk), and POSIX `RLIMIT_FSIZE` caps only individual files. Without a total cap, sequential `<8 MiB` files wrote ~3 GiB in 0.65 s (~4.6 GiB/s).

## X1-D15: Test cleanup guarantees even on failure and stray TMPDIR cleanup (Addendum 1)

- **Decision:** Remove the stray `x1_sandbox_s4rzyq6z/locked_dir` left in `$TMPDIR` by the pre-fix 00:23 run, register `addClassCleanup` in `TestSandbox.setUpClass` (covering both the external canary directory and any stray `x1_sandbox_*` created during the test session), and use `addCleanup` for environment/mock state so every test cleans up even if an assertion fails mid-test.
- **Why:** Guarantees zero temporary directory or environment leaks on test failures.


