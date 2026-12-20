# Report W7: peak memory on Windows x86-64

Contract: `contracts/W7_windows_rss.md`. Date: 2026-12-21. Decisions: `runtime/DECISIONS.md` → `## W7` (W7-D1 … W7-D5).

> **The Windows code has never run on Windows.** This Mac can't run it. Its first real test is the `windows-x86_64` CI job, on the first run after Rook pushes. Until that run passes, there is no Windows memory number.

## 1. What changed

| File | Change |
|---|---|
| `runtime/rss_check.py` | New `_peak_kib_windows(cmd)`. It starts the binary with `subprocess.Popen`, waits for it with `communicate()`, then reads `PeakWorkingSetSize` through `ctypes` → `psapi.GetProcessMemoryInfo` on `p._handle` while the `Popen` object is still alive. `peak_kib` has a new `elif system == "Windows"` branch. The "refuses on Windows" behavior is gone. The fallback `else` still refuses any other OS, with its message reworded from "no /usr/bin/time on X" to "no peak-memory method on X". The module docstring is updated. No new dependency. |
| `.github/workflows/runtime-x86.yml` | In the `windows-x86_64` job only, one new `pwsh` step right after "Run BPE encoder parity batch vs tokenizer/bpe.py". It runs `rss_check.py` against `runtime/xlm_avx2.exe`, then `runtime/xlm.exe` (`--threads 4 --max-mib 1024`), with the job's standard `$ErrorActionPreference`/`$PSNativeCommandUseErrorActionPreference` prologue and a `$LASTEXITCODE` check after each command. The diff is 10 added lines and 0 removed. The `linux` job, triggers, permissions, and all `uses:`/SHA lines are unchanged. |
| `runtime/DECISIONS.md` | Appended `## W7` with W7-D1 … W7-D5. The earlier content is byte-identical (checked with `cmp` on the original 74,294-byte prefix). |

**Linux and macOS behavior is unchanged.** Against the pre-edit copy, `diff` shows exactly 2 removed lines (the old docstring sentence and the old `else` message) and 53 added lines. The `Linux` and `Darwin` branches and the shared rc/regex check are the same text. The output row format `RSS <System>-<machine> <q> <case>: <MiB> MiB (limit <L>) PASS|FAIL` and the JSON line didn't change.

**Fail-closed rules on Windows.** Each of these ends in `SystemExit` with an `rss_check:` message and a non-zero exit, and none of them prints a number:
- `ctypes.WinDLL`/`psapi` can't be loaded;
- the `Popen` has no `_handle`;
- the child's exit code is non-zero (rc, command, and stderr tail, the same shape as the POSIX message);
- `GetProcessMemoryInfo` returns FALSE (the message includes `GetLastError`);
- `PeakWorkingSetSize == 0`.

## 2. Local command output (macOS arm64, 2026-12-21 01:12 IST)

```
$ .venv/bin/python runtime/rss_check.py --bin runtime/xlm --threads 4
RSS Darwin-arm64 q8 short: 118.17 MiB (limit 1024.0) PASS
RSS Darwin-arm64 q8 ctx1000: 185.64 MiB (limit 1024.0) PASS
RSS Darwin-arm64 q4 short: 65.67 MiB (limit 1024.0) PASS
RSS Darwin-arm64 q4 ctx1000: 133.19 MiB (limit 1024.0) PASS
{"platform": "Darwin-arm64", "model": "D6 random seed 42", "config": {"dim": 768, "n_layers": 12, "n_heads": 12, "ffn_dim": 2048, "vocab_size": 32768, "max_seq": 1024, "norm_eps": 1e-05, "rope_base": 10000.0}, "rows": [{"quant": "q8", "case": "short", "peak_rss_mib": 118.17, "model_file_mib": 111.64, "ok": true}, {"quant": "q8", "case": "ctx1000", "peak_rss_mib": 185.64, "model_file_mib": 111.64, "ok": true}, {"quant": "q4", "case": "short", "peak_rss_mib": 65.67, "model_file_mib": 59.14, "ok": true}, {"quant": "q4", "case": "ctx1000", "peak_rss_mib": 133.19, "model_file_mib": 59.14, "ok": true}]}
exit=0
```

| Row | Contract value | Before edit (01:10) | After edit (01:12) | Max gap |
|---|---|---|---|---|
| q8 short | 118.19 | 118.17 | 118.17 | 0.02 |
| q8 ctx1000 | 185.67 | 185.66 | 185.64 | 0.03 |
| q4 short | 65.69 | 65.66 | 65.67 | 0.03 |
| q4 ctx1000 | 133.19 | 133.19 | 133.19 | 0.00 |

All four rows PASS, exit 0, and every row is within ±2 MiB (the worst gap is 0.03 MiB).

**AST check.** There is no `python` on this shell's PATH: zsh reports `operation not permitted: python`, and `whence -a python` is empty. So the contract's literal `python -c ...` could not run. I ran the identical one-liner with the two interpreters that exist:

```
$ python3 -c "import ast,sys; ast.parse(open('runtime/rss_check.py').read())"        → exit 0
$ .venv/bin/python -c "import ast,sys; ast.parse(open('runtime/rss_check.py').read())" → exit 0
```

**Extra check beyond the contract (scratch only, not in the repo):** a harness that fakes `ctypes.WinDLL`/`ctypes.get_last_error` and gives `Popen` a fake `_handle`, then drives `_peak_kib_windows` on macOS:

```
happy ('ok', 125952)                                   # fake peak 123 MiB + 517 B → 125952 KiB
seen {'dll': ('psapi', True), 'handle': 4242, 'cb': 80, 'cb_field': 80, '_last': 0}
api_fail ('exit', 'rss_check: GetProcessMemoryInfo failed (GetLastError=5): /usr/bin/true')
zero_peak ('exit', 'rss_check: GetProcessMemoryInfo returned PeakWorkingSetSize=0: /usr/bin/true')
rc_fail ('exit', 'rss_check: run failed (rc=1): /usr/bin/false')
no_handle ('exit', 'rss_check: Popen has no process handle (rc=0); refusing to report a memory number')
no_windll ('exit', "rss_check: cannot load psapi.GetProcessMemoryInfo (module 'ctypes' has no attribute 'WinDLL'); refusing to report a memory number")
```

This exercises the Python wiring and every fail-closed branch. It does **not** exercise Win32. `cb` is 80 here because `wintypes.DWORD` is `c_ulong`, which is 8 bytes on LP64 macOS. On Windows (LLP64) it is 4 bytes, so `cb` will be 72. The code passes `sizeof()`, not a literal.

## 3. `ctypes` signatures used

```python
from ctypes import wintypes

class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("PageFaultCount", wintypes.DWORD),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]

psapi = ctypes.WinDLL("psapi", use_last_error=True)
psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
# BOOL GetProcessMemoryInfo(HANDLE Process, PPROCESS_MEMORY_COUNTERS ppsmemCounters, DWORD cb);

pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)          # 72 on Windows x64
ok = psapi.GetProcessMemoryInfo(wintypes.HANDLE(int(p._handle)), ctypes.byref(pmc), pmc.cb)
err = ctypes.get_last_error()
kib = pmc.PeakWorkingSetSize // 1024                     # bytes → KiB, truncation < 1 KiB
```

## 4. Untested on real Windows

Nothing in this list has run. The first real test is the `windows-x86_64` job on the CI run after Rook pushes.

1. **The Win32 call itself:** that `psapi.dll` loads under `ctypes.WinDLL`, and that `GetProcessMemoryInfo` returns TRUE with a non-zero `PeakWorkingSetSize` on the handle of a process that has **already exited**. I expect this to work, because an open handle keeps the process object and its counters. That expectation is not verified.
2. **Handle lifetime:** the claim that `p._handle` is still open after `communicate()`. It rests on reading CPython 3.14.11's `subprocess.py` (`Handle.Close` runs only from `__del__`; `wait`, `communicate`, and `__exit__` don't close it), not on a Windows run. `_handle` is a private attribute. If a future CPython removes it, the script exits non-zero rather than misreporting.
3. **Access rights:** `CreateProcess` handles carry `PROCESS_ALL_ACCESS`, which covers what `GetProcessMemoryInfo` needs (`PROCESS_QUERY_INFORMATION` or `PROCESS_QUERY_LIMITED_INFORMATION`, plus `PROCESS_VM_READ`). Not observed.
4. **The CI step:** YAML validity wasn't machine-checked (no YAML parser in `.venv`, and installing one is outside the contract), and neither were `pwsh` execution or the step's run time on `windows-latest`. Each `rss_check.py` invocation took about 12 s on this Mac.
5. **Values and their meaning:** what the Windows rows will read. `PeakWorkingSetSize` is the closest Windows analog to Linux/macOS max RSS (both count touched pages of the mapped model file), but it isn't the identical metric: Windows can trim working sets, and allocation accounting differs. Expect Windows numbers near Linux's (q8 115.57 / 185.29, q4 63.05 / 132.69 MiB, CI run 50669739373), not equal to them.
6. **Row label:** on Windows, `platform.machine()` returns `AMD64`, so rows will read `RSS Windows-AMD64 …`. The format is unchanged; only the value differs from Linux's `x86_64`.
