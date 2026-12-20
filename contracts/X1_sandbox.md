# Contract X1: code-execution sandbox for C9 (S1-G, gate G4)

Owner: Antigravity agent. Reviewer: Rook (I attack it before C9 uses it). Written 2026-12-21 ~00:20 IST. Himank approved building it on 2026-12-21 ("Yes, build sandbox").

## Why

C9 currently only syntax-checks the 21 Python rubric items in the eval bank (14 coding, 7 matplotlib). This sandbox lets C9 also record "does it run" and "does it render a non-blank image" **without ever running model-written code unsandboxed** (SECURITY.md S1-G). The code being run is untrusted and may be adversarial.

## Files

- **You own:** a new folder `sandbox/` (code, tests, `DECISIONS.md`, `REPORT.md`).
- **Off limits:** everything else, including `evaluate/` (the main session wires your API in), `eval/` (frozen), and `SECURITY.md`.
- **No network, no downloads, no installs.** Use only the Python standard library, plus the macOS `/usr/bin/sandbox-exec` that is already present.
- **Never read real secret locations** (`~/.ssh`, `~/.aws`, `~/.config`, keychains, `.env` files, the `Rook` folder). Tests use canary files you create yourself in temp directories.

## API (exact; the main session codes against this)

```python
# sandbox/run.py
@dataclass(frozen=True)
class Result:
    status: str          # "ok" | "error" | "timeout" | "killed" | "refused"
    returncode: int | None
    stdout: str          # decoded UTF-8 with errors="replace", capped at 64 KiB (note truncation in `notes`)
    stderr: str          # same cap
    wall_s: float
    files: dict[str, bytes]  # files the code wrote in its working dir, only names matching `collect` globs, each capped at 4 MiB, at most 8 files
    notes: list[str]

def run_python(code: str, *, stdin: str = "", timeout_s: float = 5.0, collect: tuple[str, ...] = (),
               allow_matplotlib: bool = False) -> Result: ...

def self_test() -> None:  # raises SandboxUnavailable if any isolation property below can't be demonstrated right now
```

`run_python` **fails closed**: if `self_test()` hasn't passed in this process, it calls it first, and returns `status="refused"` (never runs the code) if isolation can't be established.

## Required isolation (each one demonstrated by a test that would fail without it)

1. **Separate process** using the project's `.venv` Python with `-I` (isolated mode). The code is written to a file in a fresh, empty temporary working directory, which is deleted afterward.
2. **No network:** sockets to an IP literal and DNS lookups both fail. On macOS, enforce with a `sandbox-exec` profile that denies `network*`. On Linux, if no equivalent is available, `self_test` fails and runs are refused; never fall back silently.
3. **Filesystem:**
   - writes only inside the temporary working directory;
   - reads denied for the user's home directory except the project's `.venv` and the Python installation it needs;
   - a canary file you create in a temp "home-like" directory outside the sandbox is unreadable.
4. **Minimal environment:** only `PATH=/usr/bin:/bin`, `HOME=<tmpdir>`, `TMPDIR=<tmpdir>`, `LANG=C.UTF-8`, plus `MPLBACKEND=Agg` and `MPLCONFIGDIR=<tmpdir>` when `allow_matplotlib`. A sentinel variable set in the parent must not be visible.
5. **Limits via `resource.setrlimit`** in the child before exec:
   - CPU time;
   - file size (8 MiB);
   - open files (64);
   - processes (fork-bomb defense).
   macOS does not reliably enforce `RLIMIT_AS`/`RLIMIT_DATA`, so **measure** whether your memory limit works. If it doesn't, add a parent-side watchdog that polls the child's resident memory (`ps -o rss= -p <pid>` of the child you spawned) and kills it above 1 GiB. Report which mechanism actually stopped a 4 GiB allocation.
6. **Timeout:** wall-clock `timeout_s`. The child runs in its own session/process group; on timeout, kill **that group** (handle from your own `Popen`, never `pkill` or PIDs computed from `ps` listings). No grandchild may survive: test with code that forks a sleeping grandchild and exits.
7. **Output limits:** 64 KiB per stream, read without deadlock (for example, `communicate` with a pipe drain). A 100 MB print must not exhaust memory.
8. **No code execution in the parent:** never `exec`/`eval`/`import` the untrusted code in the evaluating process, and never use `shell=True`.

## Required tests (`sandbox/test_sandbox.py`, at most 75 s, stdlib `unittest`)

At least these attack cases, each asserting the exact expected `status`:

- benign print;
- matplotlib saves a PNG that comes back in `files`;
- infinite loop;
- `time.sleep(60)`;
- fork bomb;
- 4 GiB allocation;
- 100 MB stdout;
- socket connect to `1.1.1.1:53`;
- `socket.getaddrinfo("example.com")`;
- write to `/tmp/x` outside the work dir;
- read the canary;
- read `os.environ` sentinel;
- spawn a grandchild that outlives the child;
- `os.kill(os.getppid(), 9)`;
- symlink from the work dir to the canary, then read it;
- `ctypes` call;
- `subprocess.run(["curl", ...])`;
- very deep recursion;
- a file of 20 MiB;
- open 10,000 files;
- non-UTF-8 output;
- empty code;
- code that reads stdin.

Plus a **rubric harness check:**
- run each of the 21 Python reference answers in `eval/bank.jsonl` (rubric items, `coding` and `design_rendering`) through the sandbox;
- report status and wall time for each;
- every reference should be `ok`, and every matplotlib one should return a non-blank PNG (pixel standard deviation > 0).

## Deliverables

- `sandbox/run.py`
- `sandbox/test_sandbox.py`
- `sandbox/DECISIONS.md` (X1-D1, X1-D2, …)
- `sandbox/REPORT.md`, containing:
  - every test with its measured result and the command that ran it;
  - the memory-limit finding;
  - the 21-reference table;
  - an honest list of what the sandbox does **not** protect against (for example, macOS `sandbox-exec` is deprecated; CPU side channels).

## Process rules

If any requirement can't be met on this Mac, stop and write it in `sandbox/DECISIONS.md` instead of weakening it. Never kill a process you didn't spawn.

## Addendum 1 (2026-12-21 ~00:45 IST, after Rook's attack round)

Rook's 26 independent attacks all held, with one gap: **no total disk cap**. Files under the 8 MiB per-file limit wrote 3 GB in 0.65 s (Rook stopped there), so a 5 s run could write about 20 GB.

1. Cap the work directory's **total** size at **256 MiB**. Use a parent-side watchdog, in the same poll loop as the RSS watchdog, that sums file sizes in the work dir (without following symlinks) and kills the process group above the cap with `status="killed"` and a `"disk watchdog"` note. If you find a cheaper hard limit that works on macOS, measure it and use it instead.
2. Add tests:
   - many 7 MiB files: killed before 256 MiB + one poll interval of writing, and report the measured peak;
   - one sparse file via `truncate` to 10 GiB (`RLIMIT_FSIZE` should stop it; confirm);
   - a hard-link or directory-nesting attempt to hide size.
3. Remove the stray `x1_sandbox_*/locked_dir` folder your own development run left in `$TMPDIR` at 00:23, and make sure tests clean up after themselves even when a test fails.
4. Update REPORT.md and log decisions as X1-D14 onward.
