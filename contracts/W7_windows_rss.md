# Contract W7: peak memory on Windows x86-64 (follow-up to the 16 GB target, D4)

Owner: Antigravity agent. Reviewer: Rook. Status: started 2026-12-21.

## Why
`runtime/rss_check.py` measures peak resident memory of the full-size D6 model on Linux and macOS through `/usr/bin/time`.
Windows has no `/usr/bin/time`, so the script refuses there and Windows memory is unmeasured.
CI run 50669739373 measured Linux x86-64 at q8 115.57 / 185.29 MiB and q4 63.05 / 132.69 MiB (short / 1000-token context).

## Files you own (edit only these)
- `runtime/rss_check.py`
- `.github/workflows/runtime-x86.yml`: **only** the `windows` job. Do not touch the `linux` job, the triggers, permissions, or any `uses:` line or pinned SHA.
- `runtime/REPORT_W7.md` and `runtime/DECISIONS.md` (append a `## W7` section; never edit earlier sections).

## Off limits
Everything else. In particular `runtime/xlm.c`, `runtime/*.h`, `runtime/export.py`, `runtime/test_runtime.py`, the Makefile, `build_windows.bat`, `model/`, `train/`, `data/`, `eval/`, `sft_data/`, `runs/`, every doc at the repo root, and git (no commits, no pushes, no branches).
Never read `.env*`, `~/.ssh`, `~/.config`, or any credential or key file.

## What to build
1. In `rss_check.py`, add a Windows path that needs **no new dependency** (no psutil):
   - Start the binary with `subprocess.Popen`, wait for it, then read `PeakWorkingSetSize` with `ctypes` and `psapi.GetProcessMemoryInfo` (`PROCESS_MEMORY_COUNTERS`) on the process handle **before** the `Popen` object is released.
   - Fail closed: non-zero exit, a failed API call, or a zero peak all exit non-zero with a clear message. Never report a guessed number.
   - Keep the Linux and macOS paths **byte-for-byte unchanged in behavior**. Output lines keep the exact format `RSS <System>-<machine> <q> <case>: <MiB> MiB (limit <L>) PASS|FAIL`.
   - Remove the "refuses on Windows" behavior and update the module docstring.
2. In the `windows` job, add one step after the encoder parity step:
   - `python runtime/rss_check.py --bin runtime/xlm_avx2.exe --threads 4 --max-mib 1024`, then the same for `runtime/xlm.exe`.
   - Use the same shell style the job's other steps use.
3. Local check on this Mac: `.venv/bin/python runtime/rss_check.py --bin runtime/xlm --threads 4` must print the same four rows as before, all PASS, exit 0.
   - Today's values: q8 118.19 / 185.67, q4 65.69 / 133.19 MiB, ±2 MiB.
   - Also run `python -c "import ast,sys; ast.parse(open('runtime/rss_check.py').read())"`.
4. Windows code cannot run here. Say so plainly in the report, and say that the first real test is the CI run after Rook pushes.

## Report
Write `runtime/REPORT_W7.md` with:
- what changed;
- the exact local command output;
- the `ctypes` signatures you used;
- what is untested on real Windows.

Log every choice in `runtime/DECISIONS.md` under `## W7` as it happens.
Stop when the report is written. Do not start other work.
