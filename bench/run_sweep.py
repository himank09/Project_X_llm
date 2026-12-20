"""Stage 0 sweep: every (framework, size, dtype) in its own subprocess.

Each result is appended to results/stage0_bench.jsonl as soon as it finishes.
A relaunch skips configs that already succeeded and retries the ones that failed.

Usage: python bench/run_sweep.py [--sizes XS S M L] [--timeout 900]
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results" / "stage0_bench.jsonl"
SCRIPTS = {"torch-mps": "bench/bench_torch.py", "mlx": "bench/bench_mlx.py"}


def done_keys():
    keys = set()
    if RESULTS.exists():
        for line in RESULTS.read_text().splitlines():
            r = json.loads(line)
            if r.get("ok"):
                keys.add((r["key_framework"], r["key_size"], r["key_dtype"]))
    return keys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", nargs="+", default=["XS", "S", "M", "L"])
    ap.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args()

    RESULTS.parent.mkdir(exist_ok=True)
    dtypes = {"torch-mps": ("bf16", "fp32"), "mlx": ("bf16", "fp32", "mixed")}
    jobs = [(fw, s, dt) for s in args.sizes for fw in SCRIPTS for dt in dtypes[fw]]
    finished = done_keys()
    sweep_t0 = time.time()
    for n, (fw, size, dtype) in enumerate(jobs, 1):
        tag = f"[{n}/{len(jobs)}] {fw} {size} {dtype}"
        if (fw, size, dtype) in finished:
            print(f"{tag}: already done, skipping", flush=True)
            continue
        t0 = time.time()
        cmd = [sys.executable, SCRIPTS[fw], "--size", size, "--dtype", dtype]
        rec = dict(key_framework=fw, key_size=size, key_dtype=dtype)
        try:
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=args.timeout)
            lines = [l for l in p.stdout.splitlines() if l.startswith("RESULT ")]
            if p.returncode == 0 and lines:
                rec.update(ok=True, **json.loads(lines[-1][len("RESULT "):]))
            else:
                rec.update(ok=False, returncode=p.returncode, stderr_tail=p.stderr[-2000:])
            if p.stderr.strip():
                rec["stderr_warnings"] = [l for l in p.stderr.splitlines() if "WARNING" in l][-5:]
        except subprocess.TimeoutExpired:
            rec.update(ok=False, error=f"timeout after {args.timeout}s")
        rec["wall_s"] = round(time.time() - t0, 1)
        with RESULTS.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        elapsed = time.time() - sweep_t0
        status = f"{rec.get('tokens_per_s')} tok/s" if rec.get("ok") else "FAILED"
        print(f"{tag}: {status} in {rec['wall_s']}s (sweep elapsed {elapsed:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
