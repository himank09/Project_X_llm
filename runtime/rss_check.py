"""Peak resident memory of the runtime on the full-size D6 model (random weights), for the 16 GB target.

Builds q8 and q4 (group size 64) D6 models from export.make_random(seed=42), then measures peak RSS with
/usr/bin/time (-v on Linux, -l on macOS) for a 1-token run and a 1000-token-context run, the same two cases as
runtime/REPORT.md section 2.2. Exits non-zero if any run fails or any peak exceeds --max-mib.
Windows has no /usr/bin/time; this script refuses there rather than reporting nothing.

    python runtime/rss_check.py --bin runtime/xlm --threads 4 --max-mib 1024
"""
from __future__ import annotations

import argparse, json, platform, re, subprocess, sys, tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from runtime.export import DEFAULT_CONFIG, export_xlm, make_random  # noqa: E402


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
    else:
        raise SystemExit(f"rss_check: no /usr/bin/time on {system}; refusing to report a memory number")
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
