"""Reproducible full-size benchmark and W3 correctness/quality report (chunk C7).

Measures on the local machine for the full D6 random model (dim=768, L=12,
H=12, ffn=2048, vocab=32768, max_seq=1024) in f32, q8 (group_size=64), and
q4 (group_size=64, plus q4 group_size=32 size/quality):
  - Exact file sizes (.xlm and .vocab)
  - Peak RSS memory via /usr/bin/time -l (full decode touching weights + KV cache)
  - Load time (mmap+validate, full init, and time-to-first-token)
  - Interleaved decode throughput (tok/s, mean and worst-case step) at context
    positions 1, 256, and 1000 for 1 and 8 threads, optionally paired against a
    baseline binary (e.g. runtime/xlm_preW3) to verify <= 5% regression on f32/q8
  - Optional --w3-verify section: q4 C vs Python dequantize+ref_forward parity
    (3 models, 2 shapes, 2 group sizes, 3 prompts) and q4 vs f32 / q8 vs f32
    quality metrics (mean/max logit error, cosine, top-1 agreement)

Usage:
    .venv/bin/python -B -m runtime.bench_runtime --baseline runtime/xlm_preW3 --rounds 4 --w3-verify
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import statistics
import subprocess
import sys
import tempfile
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from runtime.export import (  # noqa: E402
    DEFAULT_CONFIG,
    export_vocab,
    export_xlm,
    load_xlm_as_f32,
    make_random,
    make_synthetic_tokenizer,
    sha256_file,
)
from runtime.ref_forward import forward as ref_forward  # noqa: E402

DECODE_STEPS = 20  # --steps 21 => 1 prompt-final + 20 cached decode steps
RUNS = 3
CONTEXT_POSITIONS = (1, 256, 1000)
THREAD_COUNTS = (1, 8)


def _parse_bench_line(stderr: str) -> dict[str, float]:
    for line in stderr.splitlines():
        if line.startswith("BENCH "):
            out: dict[str, float] = {}
            for kv in line.split()[1:]:
                k, v = kv.split("=", 1)
                out[k] = float(v)
            return out
    raise RuntimeError(f"Missing BENCH line in stderr:\n{stderr}")


def _parse_macos_max_rss(stderr: str) -> int:
    m = re.search(r"(\d+)\s+maximum resident set size", stderr)
    if not m:
        raise RuntimeError(f"Could not parse maximum resident set size from:\n{stderr}")
    return int(m.group(1))


def _measure_rss_and_load(
    binary: Path, model_path: Path, vocab_path: Path, prompt_1000: str, threads: int
) -> dict[str, float]:
    # RUNS runs of --ids 1 --steps 1 for load_ms (mmap, init, first-tok with page faults)
    mmap_runs: list[float] = []
    init_runs: list[float] = []
    ft_runs: list[float] = []
    rss_short: list[int] = []
    b: dict[str, float] = {"threads": float(threads)}
    for _ in range(RUNS):
        cmd = [
            "/usr/bin/time",
            "-l",
            str(binary),
            str(model_path),
            "--vocab",
            str(vocab_path),
            "--ids",
            "1",
            "--steps",
            "1",
            "--threads",
            str(threads),
            "--bench",
        ]
        p = subprocess.run(cmd, capture_output=True, text=True, check=True)
        b = _parse_bench_line(p.stderr)
        mmap_runs.append(b["mmap_ms"])
        init_runs.append(b["init_ms"])
        ft_runs.append(b["prompt_tok0_ms"])
        rss_short.append(_parse_macos_max_rss(p.stderr))

    # Peak RSS at full context (1000 tokens + 4 decode steps) so KV cache + tok_emb are fully faulted
    cmd_full = [
        "/usr/bin/time",
        "-l",
        str(binary),
        str(model_path),
        "--vocab",
        str(vocab_path),
        "--ids",
        prompt_1000,
        "--steps",
        "4",
        "--threads",
        str(threads),
        "--bench",
    ]
    p_full = subprocess.run(cmd_full, capture_output=True, text=True, check=True)
    rss_full = _parse_macos_max_rss(p_full.stderr)

    return {
        "threads": int(b["threads"]),
        "mmap_ms_median": round(statistics.median(mmap_runs), 3),
        "mmap_ms_max": round(max(mmap_runs), 3),
        "init_ms_median": round(statistics.median(init_runs), 3),
        "init_ms_max": round(max(init_runs), 3),
        "prompt_tok0_ms_median": round(statistics.median(ft_runs), 3),
        "prompt_tok0_ms_max": round(max(ft_runs), 3),
        "peak_rss_short_bytes": max(rss_short),
        "peak_rss_short_mib": round(max(rss_short) / (1024**2), 2),
        "peak_rss_ctx1000_bytes": rss_full,
        "peak_rss_ctx1000_mib": round(rss_full / (1024**2), 2),
    }


def _run_decode_once(
    binary: Path, model_path: Path, prompt_csv: str, threads: int
) -> dict[str, float]:
    cmd = [
        str(binary),
        str(model_path),
        "--ids",
        prompt_csv,
        "--steps",
        str(DECODE_STEPS + 1),
        "--threads",
        str(threads),
        "--bench",
    ]
    p = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return _parse_bench_line(p.stderr)


def _summarize_decode_runs(
    runs: list[dict[str, float]], ctx_pos: int, threads: int
) -> dict[str, float]:
    avg_tps_runs = [r["avg_tok_s"] for r in runs]
    med_ms_runs = [r["step_median_ms"] for r in runs]
    max_ms_runs = [r["step_max_ms"] for r in runs]
    min_ms_runs = [r["step_min_ms"] for r in runs]
    worst_step_ms = max(max_ms_runs)
    worst_tok_s = 1000.0 / worst_step_ms if worst_step_ms > 0 else 0.0
    return {
        "ctx_pos": ctx_pos,
        "threads": threads,
        "runs": len(runs),
        "steps_per_run": DECODE_STEPS,
        "avg_tok_s_mean": round(statistics.mean(avg_tps_runs), 2),
        "avg_tok_s_median": round(statistics.median(avg_tps_runs), 2),
        "worst_tok_s": round(worst_tok_s, 2),
        "step_min_ms": round(min(min_ms_runs), 3),
        "step_median_ms": round(statistics.median(med_ms_runs), 3),
        "step_max_ms": round(worst_step_ms, 3),
    }


def _measure_interleaved_decode(
    entries: list[tuple[str, Path, Path]],
    prompt_csv: str,
    ctx_pos: int,
    threads: int,
    rounds: int,
) -> dict[str, dict[str, float]]:
    """Run mirrored interleaved rounds (A,B,... / ...,B,A) to cancel load/thermal drift."""
    collected: dict[str, list[dict[str, float]]] = {label: [] for label, _, _ in entries}
    for rnd in range(rounds):
        order = entries if (rnd % 2 == 0) else list(reversed(entries))
        for label, binary, mpath in order:
            collected[label].append(_run_decode_once(binary, mpath, prompt_csv, threads))
    return {
        label: _summarize_decode_runs(runs, ctx_pos, threads)
        for label, runs in collected.items()
    }


def _dump_c_logits(
    binary: Path, model_path: Path, ids: list[int], vocab_size: int, out_path: Path, threads: int = 4
) -> np.ndarray:
    cmd = [
        str(binary),
        str(model_path),
        "--ids",
        ",".join(str(x) for x in ids),
        "--steps",
        "0",
        "--threads",
        str(threads),
        "--dump-logits",
        str(out_path),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    return np.fromfile(out_path, dtype="<f4").reshape(len(ids), vocab_size)


def _run_w3_correctness_and_quality(
    td: Path,
    xlm_mt: Path,
    xlm_portable: Path,
    full_f32: Path,
    full_q8: Path,
    full_q4_gs64: Path,
    full_q4_gs32: Path,
) -> dict[str, Any]:
    """Run W3 correctness (3 models, 2 shapes, 2 group sizes, 3 prompts) + quality report."""
    small_cfg = {
        "dim": 128,
        "n_layers": 3,
        "n_heads": 4,
        "ffn_dim": 256,
        "vocab_size": 320,
        "max_seq": 256,
        "norm_eps": 1e-5,
        "rope_base": 10000.0,
    }
    small_w1 = make_random(seed=101, config=small_cfg)
    small_w2 = make_random(seed=202, config=small_cfg)
    small_q4_gs32 = export_xlm(small_w1, td / "corr_small_gs32.xlm", weight_type="q4", group_size=32)
    small_q4_gs64 = export_xlm(small_w2, td / "corr_small_gs64.xlm", weight_type="q4", group_size=64)

    prompt_lens = (1, 17, 64)
    rng = np.random.default_rng(20261220)
    full_v = int(DEFAULT_CONFIG["vocab_size"])
    small_v = int(small_cfg["vocab_size"])
    full_prompts = [rng.integers(0, full_v, size=n).tolist() for n in prompt_lens]
    small_prompts = [rng.integers(0, small_v, size=n).tolist() for n in prompt_lens]

    # 1. Correctness: C q4 vs Python load_xlm_as_f32 + ref_forward across 3 models
    corr_models = [
        ("full_D6_seed42_gs64", full_q4_gs64, full_v, full_prompts),
        ("small_128x3_seed101_gs32", small_q4_gs32, small_v, small_prompts),
        ("small_128x3_seed202_gs64", small_q4_gs64, small_v, small_prompts),
    ]
    correctness: dict[str, Any] = {}
    for mlabel, mpath, v_size, plist in corr_models:
        deq_w = load_xlm_as_f32(mpath)
        per_prompt = []
        for idx, ids in enumerate(plist):
            ref_l = ref_forward(deq_w, ids)
            c_neon = _dump_c_logits(xlm_mt, mpath, ids, v_size, td / f"c_{mlabel}_{idx}_neon.bin", threads=4)
            c_port = _dump_c_logits(xlm_portable, mpath, ids, v_size, td / f"c_{mlabel}_{idx}_port.bin", threads=4)
            diff_neon = float(np.max(np.abs(c_neon - ref_l)))
            diff_port = float(np.max(np.abs(c_port - ref_l)))
            per_prompt.append(
                {
                    "prompt_len": len(ids),
                    "neon_max_abs_diff": float(f"{diff_neon:.6e}"),
                    "portable_max_abs_diff": float(f"{diff_port:.6e}"),
                    "pass_le_1e4": bool(diff_neon <= 1e-4 and diff_port <= 1e-4),
                }
            )
        correctness[mlabel] = per_prompt

    # 2. Quality report on full-size D6 random model (seed=42) across the same 3 prompts
    f32_dumps = [
        _dump_c_logits(xlm_mt, full_f32, ids, full_v, td / f"qual_f32_{i}.bin", threads=8)
        for i, ids in enumerate(full_prompts)
    ]

    def _eval_vs_f32(label: str, mpath: Path) -> dict[str, Any]:
        per_prompt = []
        all_diffs = []
        all_top1_hits = 0
        all_positions = 0
        all_f32_flat = []
        all_q_flat = []
        for i, ids in enumerate(full_prompts):
            ql = _dump_c_logits(xlm_mt, mpath, ids, full_v, td / f"qual_{label}_{i}.bin", threads=8)
            fl = f32_dumps[i]
            abs_diff = np.abs(ql - fl)
            hits = int(np.sum(np.argmax(ql, axis=-1) == np.argmax(fl, axis=-1)))
            cos = float(
                np.dot(fl.ravel().astype(np.float64), ql.ravel().astype(np.float64))
                / (
                    np.linalg.norm(fl.ravel().astype(np.float64))
                    * np.linalg.norm(ql.ravel().astype(np.float64))
                )
            )
            per_prompt.append(
                {
                    "prompt_len": len(ids),
                    "mean_abs_diff": round(float(np.mean(abs_diff)), 6),
                    "max_abs_diff": round(float(np.max(abs_diff)), 6),
                    "cosine": round(cos, 6),
                    "top1_matches": hits,
                    "top1_total": len(ids),
                    "top1_agreement_pct": round(100.0 * hits / len(ids), 2),
                }
            )
            all_diffs.append(abs_diff.ravel())
            all_top1_hits += hits
            all_positions += len(ids)
            all_f32_flat.append(fl.ravel().astype(np.float64))
            all_q_flat.append(ql.ravel().astype(np.float64))
        cat_diff = np.concatenate(all_diffs)
        f_cat = np.concatenate(all_f32_flat)
        q_cat = np.concatenate(all_q_flat)
        agg_cos = float(np.dot(f_cat, q_cat) / (np.linalg.norm(f_cat) * np.linalg.norm(q_cat)))
        return {
            "per_prompt": per_prompt,
            "aggregate": {
                "total_positions": all_positions,
                "mean_abs_diff": round(float(np.mean(cat_diff)), 6),
                "max_abs_diff": round(float(np.max(cat_diff)), 6),
                "cosine": round(agg_cos, 6),
                "top1_matches": all_top1_hits,
                "top1_total": all_positions,
                "top1_agreement_pct": round(100.0 * all_top1_hits / all_positions, 2),
            },
        }

    quality = {
        "q8_gs64_vs_f32": _eval_vs_f32("q8_gs64", full_q8),
        "q4_gs64_vs_f32": _eval_vs_f32("q4_gs64", full_q4_gs64),
        "q4_gs32_vs_f32": _eval_vs_f32("q4_gs32", full_q4_gs32),
    }
    return {"correctness": correctness, "quality_random_D6_seed42": quality}


def main() -> None:
    ap = argparse.ArgumentParser(description="Benchmark runtime f32/q8/q4 sizes, RSS, load, and interleaved decode tok/s.")
    ap.add_argument(
        "--baseline",
        type=Path,
        default=None,
        help="Optional pre-change xlm binary (e.g. runtime/xlm_preW3) for interleaved A/B regression check",
    )
    ap.add_argument("--rounds", type=int, default=4, help="Interleaved decode rounds per (threads, pos) cell")
    ap.add_argument("--skip-rss", action="store_true", help="Skip /usr/bin/time -l load & RSS sweep")
    ap.add_argument("--w3-verify", action="store_true", help="Also run W3 q4 correctness (3 models x 3 prompts) and quality report")
    args = ap.parse_args()

    subprocess.run(
        ["make", "-C", str(RUNTIME_DIR), "all", "single", "portable"],
        check=True,
        capture_output=True,
        text=True,
    )
    xlm_mt = RUNTIME_DIR / "xlm"
    xlm_portable = RUNTIME_DIR / "xlm_portable"
    baseline_bin = args.baseline.resolve() if args.baseline is not None else None
    if baseline_bin is not None and not baseline_bin.exists():
        raise FileNotFoundError(f"Baseline binary not found: {baseline_bin}")

    with tempfile.TemporaryDirectory(prefix="xlm_bench_") as td_str:
        td = Path(td_str)
        weights = make_random(seed=42, config=DEFAULT_CONFIG)
        tok = make_synthetic_tokenizer(int(DEFAULT_CONFIG["vocab_size"]))
        vocab_path = export_vocab(tok, td / "model.vocab")
        vsha = sha256_file(vocab_path)
        f32_path = export_xlm(weights, td / "model_f32.xlm", quant="f32", vocab_sha256=vsha)
        q8_path = export_xlm(
            weights, td / "model_q8.xlm", quant="q8", group_size=64, vocab_sha256=vsha
        )
        q4_gs64_path = export_xlm(
            weights, td / "model_q4_gs64.xlm", weight_type="q4", group_size=64, vocab_sha256=vsha
        )
        q4_gs32_path = export_xlm(
            weights, td / "model_q4_gs32.xlm", weight_type="q4", group_size=32, vocab_sha256=vsha
        )

        rng = np.random.default_rng(20261220)
        prompts = {
            pos: ",".join(
                str(int(x))
                for x in rng.integers(0, int(DEFAULT_CONFIG["vocab_size"]), size=pos)
            )
            for pos in CONTEXT_POSITIONS
        }

        results: dict[str, Any] = {
            "config": DEFAULT_CONFIG,
            "rounds": args.rounds,
            "baseline": str(baseline_bin) if baseline_bin is not None else None,
            "files": {
                "f32_bytes": f32_path.stat().st_size,
                "f32_mib": round(f32_path.stat().st_size / (1024**2), 2),
                "q8_gs64_bytes": q8_path.stat().st_size,
                "q8_gs64_mib": round(q8_path.stat().st_size / (1024**2), 2),
                "q4_gs64_bytes": q4_gs64_path.stat().st_size,
                "q4_gs64_mib": round(q4_gs64_path.stat().st_size / (1024**2), 2),
                "q4_gs32_bytes": q4_gs32_path.stat().st_size,
                "q4_gs32_mib": round(q4_gs32_path.stat().st_size / (1024**2), 2),
                "vocab_bytes": vocab_path.stat().st_size,
                "vocab_kib": round(vocab_path.stat().st_size / 1024, 2),
            },
            "load_and_rss": {},
            "decode_interleaved": {},
        }

        if not args.skip_rss:
            for qname, mpath in (("f32", f32_path), ("q8", q8_path), ("q4_gs64", q4_gs64_path)):
                results["load_and_rss"][qname] = {}
                for thr in THREAD_COUNTS:
                    print(f"[bench] Measuring {qname} ({thr}T) load & RSS...", file=sys.stderr, flush=True)
                    results["load_and_rss"][qname][f"{thr}T"] = _measure_rss_and_load(
                        xlm_mt, mpath, vocab_path, prompts[1000], thr
                    )

        for thr in THREAD_COUNTS:
            tkey = f"{thr}T"
            results["decode_interleaved"][tkey] = {}
            for pos in CONTEXT_POSITIONS:
                print(
                    f"[bench] Interleaved decode @ {tkey}, pos={pos} ({args.rounds} rounds)...",
                    file=sys.stderr,
                    flush=True,
                )
                entries: list[tuple[str, Path, Path]] = []
                if baseline_bin is not None:
                    entries.extend(
                        [
                            ("preW3_f32", baseline_bin, f32_path),
                            ("new_f32", xlm_mt, f32_path),
                            ("preW3_q8", baseline_bin, q8_path),
                            ("new_q8", xlm_mt, q8_path),
                            ("new_q4_gs64", xlm_mt, q4_gs64_path),
                        ]
                    )
                else:
                    entries.extend(
                        [
                            ("new_f32", xlm_mt, f32_path),
                            ("new_q8", xlm_mt, q8_path),
                            ("new_q4_gs64", xlm_mt, q4_gs64_path),
                        ]
                    )
                cell = _measure_interleaved_decode(entries, prompts[pos], pos, thr, args.rounds)
                if baseline_bin is not None:
                    for wt in ("f32", "q8"):
                        old_mean = cell[f"preW3_{wt}"]["avg_tok_s_mean"]
                        new_mean = cell[f"new_{wt}"]["avg_tok_s_mean"]
                        delta = 100.0 * (new_mean - old_mean) / old_mean if old_mean > 0 else 0.0
                        cell[f"delta_{wt}_pct"] = round(delta, 2)
                results["decode_interleaved"][tkey][str(pos)] = cell

        if args.w3_verify:
            print("[bench] Running W3 correctness & quality report...", file=sys.stderr, flush=True)
            results["w3_verify"] = _run_w3_correctness_and_quality(
                td,
                xlm_mt,
                xlm_portable,
                f32_path,
                q8_path,
                q4_gs64_path,
                q4_gs32_path,
            )

        print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
