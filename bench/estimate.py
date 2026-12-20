"""Turn Stage 0 throughput into training-time estimates.

Reads results/stage0_bench.jsonl and prints, per config:
  - days to train on 20 tokens per parameter (the Chinchilla-style budget),
  - tokens reachable in 7 and 14 days of nonstop training.

These are estimates from ~20-step bursts. Sustained throughput over days
(thermal throttling, data loading, checkpointing) is not measured here.

Usage: python bench/estimate.py
"""

import json
from pathlib import Path

RESULTS = Path(__file__).resolve().parent.parent / "results" / "stage0_bench.jsonl"
TOKENS_PER_PARAM = 20
DAY = 86400


def main():
    rows = [json.loads(l) for l in RESULTS.read_text().splitlines()]
    ok = [r for r in rows if r.get("ok")]
    failed = [r for r in rows if not r.get("ok")]

    hdr = f"{'size':<4} {'params':>7} {'framework':<10} {'dtype':<14} {'tok/s':>8} {'p90/med':>7} {'TFLOP/s':>7} {'mem GB':>6} {'days@20tpp':>10} {'B tok/7d':>8} {'B tok/14d':>9}"
    print(hdr)
    print("-" * len(hdr))
    order = {"XS": 0, "S": 1, "M": 2, "L": 3}
    for r in sorted(ok, key=lambda r: (order.get(r["size"], 9), -r["tokens_per_s"])):
        tps = r["tokens_per_s"]
        n = r["params_total"]
        days = TOKENS_PER_PARAM * n / tps / DAY
        print(
            f"{r['size']:<4} {n/1e6:>6.0f}M {r['framework']:<10} {r['dtype']:<14} {tps:>8.0f} "
            f"{r['step_s_p90']/r['step_s_median']:>7.2f} {r['achieved_tflops']:>7.2f} {r['peak_mem_gb']:>6.2f} "
            f"{days:>10.2f} {tps*7*DAY/1e9:>8.2f} {tps*14*DAY/1e9:>9.2f}"
        )
    for r in failed:
        why = r.get("error") or (r.get("stderr_tail") or "")[-300:]
        print(f"FAILED: {r['key_framework']} {r['key_size']} {r['key_dtype']}: {why}")
    print(f"\n{len(ok)} ok, {len(failed)} failed, {len(rows)} total rows")


if __name__ == "__main__":
    main()
