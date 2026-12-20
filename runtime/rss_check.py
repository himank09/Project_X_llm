"""Peak resident memory of the runtime on the full-size D6 model (random weights), for the 16 GB target.

Builds q8 and q4 (group size 64) D6 models from export.make_random(seed=42), then measures peak RSS with
/usr/bin/time (-v on Linux, -l on macOS) for a 1-token run and a 1000-token-context run, the same two cases as
runtime/REPORT.md section 2.2. Exits non-zero if any run fails or any peak exceeds --max-mib.
On Windows (no /usr/bin/time) the peak is PeakWorkingSetSize from psapi.GetProcessMemoryInfo, read with ctypes
on the child's process handle after it exits (no extra dependency). A failed run, a failed API call, or a zero
peak exits non-zero; any other OS is refused rather than reported.

    python runtime/rss_check.py --bin runtime/xlm --threads 4 --max-mib 1024
"""
from __future__ import annotations

import argparse, json, platform, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.export import DEFAULT_CONFIG, export_xlm, make_random  # noqa: E402


def _peak_kib_windows(cmd: list[str]) -> int:
    """PeakWorkingSetSize of the finished child, in KiB. Fails closed; never returns a guessed number."""
    import ctypes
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

    try:
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        get_pmi = psapi.GetProcessMemoryInfo
    except (AttributeError, OSError) as e:
        raise SystemExit(f"rss_check: cannot load psapi.GetProcessMemoryInfo ({e}); refusing to report a memory number")
    get_pmi.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wintypes.DWORD]
    get_pmi.restype = wintypes.BOOL

    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="replace")
    _, err = p.communicate()
    # Read the counters while `p` is alive: CPython closes p._handle only when the Popen object is finalized.
    handle = getattr(p, "_handle", None)
    if handle is None:
        raise SystemExit(f"rss_check: Popen has no process handle (rc={p.returncode}); refusing to report a memory number")
    pmc = PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
    ok = get_pmi(wintypes.HANDLE(int(handle)), ctypes.byref(pmc), pmc.cb)
    api_err = ctypes.get_last_error()
    peak = int(pmc.PeakWorkingSetSize)
    if p.returncode != 0:
        raise SystemExit(f"rss_check: run failed (rc={p.returncode}): {' '.join(cmd)}\n{err[-800:]}")
    if not ok:
        raise SystemExit(f"rss_check: GetProcessMemoryInfo failed (GetLastError={api_err}): {' '.join(cmd)}")
    if peak <= 0:
        raise SystemExit(f"rss_check: GetProcessMemoryInfo returned PeakWorkingSetSize=0: {' '.join(cmd)}")
    return peak // 1024


def peak_kib(cmd: list[str]) -> int:
    system = platform.system()
    if system == "Linux":
        p = subprocess.run(["/usr/bin/time", "-v", *cmd], capture_output=True, text=True)
        m = re.search(r"Maximum resident set size \(kbytes\):\s*(\d+)", p.stderr)
        kib = int(m.group(1)) if m else None
    elif system == "Darwin":
        p = subprocess.run(["/usr/bin/time", "-l", *cmd], capture_output=True, text=True)
        m = re.search(r"(\d+)\s+maximum resident set size", p.stderr)
        kib = int(m.group(1)) // 1024 if m else None
    elif system == "Windows":
        return _peak_kib_windows(cmd)
    else:
        raise SystemExit(f"rss_check: no peak-memory method on {system}; refusing to report a memory number")
    if p.returncode != 0 or kib is None:
        raise SystemExit(f"rss_check: run failed (rc={p.returncode}): {' '.join(cmd)}\n{p.stderr[-800:]}")
    return kib


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--max-mib", type=float, default=1024.0)
    a = ap.parse_args()
    cfg = dict(DEFAULT_CONFIG)
    prompt_1000 = ",".join(str(1 + (i * 7919) % (int(cfg["vocab_size"]) - 1)) for i in range(1000))
    rows, bad = [], 0
    with tempfile.TemporaryDirectory() as td:
        w = make_random(seed=42, config=cfg)
        for q in ("q8", "q4"):
            mp = Path(td) / f"d6_{q}.xlm"
            export_xlm(w, str(mp), q, 64)
            for case, ids, steps in (("short", "1", "1"), ("ctx1000", prompt_1000, "4")):
                kib = peak_kib([a.bin, str(mp), "--ids", ids, "--steps", steps, "--threads", str(a.threads)])
                mib = round(kib / 1024, 2)
                ok = mib <= a.max_mib
                bad += not ok
                rows.append({"quant": q, "case": case, "peak_rss_mib": mib, "model_file_mib": round(mp.stat().st_size / 2**20, 2), "ok": ok})
                print(f"RSS {platform.system()}-{platform.machine()} {q} {case}: {mib} MiB (limit {a.max_mib}) {'PASS' if ok else 'FAIL'}")
    print(json.dumps({"platform": f"{platform.system()}-{platform.machine()}", "model": "D6 random seed 42", "config": cfg, "rows": rows}))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
