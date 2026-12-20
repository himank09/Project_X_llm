"""Cross-platform logits dump and parity verifier (Contract W5, D20/D25).

Generates 3 fixed deterministic models (covering group_size=64, 32, and 24) x
3 fixed prompts (lengths 1, 7, and 37) x 3 weight formats (f32, q8, q4) = 27 cases,
captures all prefill + decode logits and greedy tokens into a portable JSON artifact,
and compares artifacts across platforms (macOS ARM, Linux x86-64, Windows x86-64)
asserting max_abs_diff <= 1e-4 and identical greedy tokens.

Usage:
    python runtime/xcheck.py dump --bin runtime/xlm --out logits_macos.json
    python runtime/xcheck.py compare logits_macos.json logits_linux.json logits_windows.json
    python runtime/xcheck.py self-check --bin runtime/xlm
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import platform
import random
import struct
import subprocess
import sys
import tempfile
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from calc.calc import calc as ref_calc  # noqa: E402
from runtime.export import export_xlm, sha256_file  # noqa: E402

SCHEMA_VERSION = 1
DEFAULT_TOL = 1e-4
DECODE_STEPS = 4

# 3 fixed model specs covering standard (gs=64), medium (gs=32), and non-16-multiple tail (gs=24).
MODEL_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "m1_small_gs64",
        "seed": 0x57350001,
        "group_size": 64,
        "config": {
            "dim": 128,
            "n_layers": 3,
            "n_heads": 4,
            "ffn_dim": 256,
            "vocab_size": 320,
            "max_seq": 128,
            "norm_eps": 1e-5,
            "rope_base": 10000.0,
        },
    },
    {
        "name": "m2_medium_gs32",
        "seed": 0x57350002,
        "group_size": 32,
        "config": {
            "dim": 256,
            "n_layers": 4,
            "n_heads": 8,
            "ffn_dim": 512,
            "vocab_size": 512,
            "max_seq": 128,
            "norm_eps": 1e-5,
            "rope_base": 10000.0,
        },
    },
    {
        "name": "m3_tail_gs24",
        "seed": 0x57350003,
        "group_size": 24,
        "config": {
            "dim": 72,
            "n_layers": 2,
            "n_heads": 6,
            "ffn_dim": 120,
            "vocab_size": 288,
            "max_seq": 128,
            "norm_eps": 1e-5,
            "rope_base": 10000.0,
        },
    },
)

# 3 fixed prompts: single token, short sequence, and 37-token sequence (triggers pos >= 32 parallel attn).
PROMPT_SPECS: tuple[tuple[str, list[int]], ...] = (
    ("p0_len1", [7]),
    ("p1_len7", [1, 42, 13, 199, 5, 255, 88]),
    ("p2_len37", [((i * 37 + 11) % 280) for i in range(37)]),
)

QUANTS: tuple[str, ...] = ("f32", "q8", "q4")


def _splitmix64_f32_matrix(seed: int, rows: int, cols: int, scale: float = 0.04) -> tuple[np.ndarray, int]:
    """Generate a deterministic float32 matrix using pure uint64 SplitMix64 arithmetic.

    Independent of NumPy's random distribution internals so exported .xlm bytes are
    bit-for-bit identical across Python/NumPy versions and OSes.
    """
    n = rows * cols
    idx = np.arange(1, n + 1, dtype=np.uint64)
    z = (np.uint64(seed) + idx * np.uint64(0x9E3779B97F4A7C15))
    next_seed = int(z[-1]) if n > 0 else seed
    z = (z ^ (z >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
    z = (z ^ (z >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
    z = z ^ (z >> np.uint64(31))
    # Map top 24 bits cleanly to [-scale, +scale] in float32.
    u = ((z >> np.uint64(40)).astype(np.float64) * (1.0 / 16777216.0)) * 2.0 - 1.0
    mat = (u * scale).astype(np.float32).reshape(rows, cols)
    return mat, next_seed


def make_fixed_weights(spec: dict[str, Any]) -> dict[str, Any]:
    """Build deterministic weights for one of the 3 fixed W5 cross-check models."""
    cfg = dict(spec["config"])
    dim = int(cfg["dim"])
    n_layers = int(cfg["n_layers"])
    ffn_dim = int(cfg["ffn_dim"])
    vocab_size = int(cfg["vocab_size"])

    state = int(spec["seed"])
    tok_emb, state = _splitmix64_f32_matrix(state, vocab_size, dim, scale=0.05)
    weights: dict[str, Any] = {
        "config": cfg,
        "tok_emb": tok_emb,
    }
    for i in range(n_layers):
        p = f"layers.{i}."
        weights[p + "attn_norm"] = np.ones(dim, dtype=np.float32)
        weights[p + "wqkv"], state = _splitmix64_f32_matrix(state, 3 * dim, dim)
        weights[p + "wo"], state = _splitmix64_f32_matrix(state, dim, dim)
        weights[p + "mlp_norm"] = np.ones(dim, dtype=np.float32)
        weights[p + "w1"], state = _splitmix64_f32_matrix(state, ffn_dim, dim)
        weights[p + "w3"], state = _splitmix64_f32_matrix(state, ffn_dim, dim)
        weights[p + "w2"], state = _splitmix64_f32_matrix(state, dim, ffn_dim)
    weights["final_norm"] = np.ones(dim, dtype=np.float32)
    return weights


def _parse_ids_from_stdout(raw: bytes) -> list[int]:
    if b"\r\n" in raw:
        raise RuntimeError(f"Unexpected CRLF in xlm stdout (expected raw LF): {raw[:120]!r}")
    text = raw.decode("utf-8", errors="strict")
    lines = text.split("\n")
    if len(lines) < 2 or not lines[0].startswith("ids: "):
        raise RuntimeError(f"Unexpected xlm stdout format: {text[:200]!r}")
    ids_str = lines[0][len("ids: ") :].strip()
    return [int(x) for x in ids_str.split(",")] if ids_str else []


def dump_artifact(
    binary: Path,
    out_path: Path,
    threads: int = 2,
    label: str | None = None,
) -> dict[str, Any]:
    """Run all 27 fixed cases against `binary` and write the logits JSON artifact."""
    binary = binary.resolve()
    if not binary.exists():
        raise FileNotFoundError(f"Binary not found: {binary}")

    st_proc = subprocess.run(
        [str(binary), "--selftest"],
        capture_output=True,
        text=False,
        check=True,
    )
    if b"\r\n" in st_proc.stdout:
        raise RuntimeError(f"Unexpected CRLF in --selftest stdout: {st_proc.stdout!r}")
    selftest_line = st_proc.stdout.decode("utf-8", errors="strict").strip()

    cases: dict[str, dict[str, Any]] = {}
    with tempfile.TemporaryDirectory(prefix="xlm_xcheck_") as td_str:
        td = Path(td_str)
        for mspec in MODEL_SPECS:
            mname = str(mspec["name"])
            gs = int(mspec["group_size"])
            vocab_size = int(mspec["config"]["vocab_size"])
            weights = make_fixed_weights(mspec)

            for quant in QUANTS:
                mpath = td / f"{mname}_{quant}.xlm"
                if quant == "f32":
                    export_xlm(weights, mpath, weight_type="f32")
                else:
                    export_xlm(weights, mpath, weight_type=quant, group_size=gs)
                msha = sha256_file(mpath)

                for pname, prompt_ids in PROMPT_SPECS:
                    case_key = f"{mname}/{quant}/{pname}"
                    logits_bin = td / f"{mname}_{quant}_{pname}.bin"
                    cmd = [
                        str(binary),
                        str(mpath),
                        "--ids",
                        ",".join(str(x) for x in prompt_ids),
                        "--steps",
                        str(DECODE_STEPS),
                        "--temp",
                        "0",
                        "--threads",
                        str(threads),
                        "--dump-logits",
                        str(logits_bin),
                    ]
                    proc = subprocess.run(cmd, capture_output=True, text=False, check=True)
                    greedy_tokens = _parse_ids_from_stdout(proc.stdout)
                    if len(greedy_tokens) != DECODE_STEPS:
                        raise RuntimeError(
                            f"{case_key}: expected {DECODE_STEPS} tokens, got {len(greedy_tokens)}"
                        )

                    n_positions = len(prompt_ids) + DECODE_STEPS - 1
                    arr = np.fromfile(logits_bin, dtype="<f4")
                    expected_floats = n_positions * vocab_size
                    if arr.size != expected_floats:
                        raise RuntimeError(
                            f"{case_key}: expected {expected_floats} floats, got {arr.size}"
                        )
                    if not np.all(np.isfinite(arr)):
                        raise RuntimeError(f"{case_key}: non-finite logits encountered")
                    mat = arr.reshape(n_positions, vocab_size)

                    # Internal consistency check: argmax of dumped decode logits must match greedy_tokens.
                    for s_idx, tok in enumerate(greedy_tokens):
                        pos_idx = len(prompt_ids) - 1 + s_idx
                        argm = int(np.argmax(mat[pos_idx]))
                        if argm != tok:
                            raise RuntimeError(
                                f"{case_key}: step {s_idx} argmax {argm} != printed token {tok}"
                            )

                    cases[case_key] = {
                        "model": mname,
                        "quant": quant,
                        "prompt": pname,
                        "model_sha256": msha,
                        "prompt_ids": list(prompt_ids),
                        "steps": DECODE_STEPS,
                        "n_positions": n_positions,
                        "vocab_size": vocab_size,
                        "greedy_tokens": greedy_tokens,
                        "logits": [float(v) for v in arr.tolist()],
                    }

    artifact: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "label": label or f"{platform.system().lower()}-{platform.machine().lower()}",
        "platform": sys.platform,
        "system": platform.system(),
        "machine": platform.machine(),
        "binary": binary.name,
        "selftest": selftest_line,
        "threads": threads,
        "python_version": platform.python_version(),
        "numpy_version": np.__version__,
        "timestamp_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_cases": len(cases),
        "cases": cases,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(artifact, separators=(",", ":")), encoding="utf-8")
    return artifact


def compare_artifacts(
    ref_path: Path,
    other_paths: list[Path],
    tol: float = DEFAULT_TOL,
) -> tuple[bool, list[dict[str, Any]]]:
    """Compare one or more JSON artifacts against `ref_path`."""
    ref = json.loads(ref_path.read_text(encoding="utf-8"))
    if ref.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"{ref_path}: unsupported schema_version {ref.get('schema_version')!r}")
    ref_cases: dict[str, dict[str, Any]] = ref["cases"]
    expected_keys = sorted(
        f"{m['name']}/{q}/{p}"
        for m in MODEL_SPECS
        for q in QUANTS
        for p, _ in PROMPT_SPECS
    )
    if sorted(ref_cases.keys()) != expected_keys:
        raise ValueError(
            f"{ref_path}: case keys do not match canonical 3x3x3 set ({len(expected_keys)} expected)"
        )

    all_ok = True
    reports: list[dict[str, Any]] = []

    for other_path in other_paths:
        other = json.loads(other_path.read_text(encoding="utf-8"))
        if other.get("schema_version") != SCHEMA_VERSION:
            raise ValueError(
                f"{other_path}: unsupported schema_version {other.get('schema_version')!r}"
            )
        other_cases: dict[str, dict[str, Any]] = other["cases"]
        if sorted(other_cases.keys()) != expected_keys:
            raise ValueError(f"{other_path}: case keys do not match {ref_path}")

        max_by_quant: dict[str, float] = {q: 0.0 for q in QUANTS}
        overall_max = 0.0
        worst_case = ""
        token_mismatches: list[str] = []
        sha_mismatches: list[str] = []
        tol_failures: list[str] = []

        for key in expected_keys:
            rc = ref_cases[key]
            oc = other_cases[key]
            if rc["model_sha256"] != oc["model_sha256"]:
                sha_mismatches.append(f"{key}: {rc['model_sha256']} != {oc['model_sha256']}")
            if rc["prompt_ids"] != oc["prompt_ids"] or rc["steps"] != oc["steps"]:
                raise ValueError(f"{other_path}: prompt/steps mismatch on {key}")
            if rc["greedy_tokens"] != oc["greedy_tokens"]:
                token_mismatches.append(f"{key}: {rc['greedy_tokens']} != {oc['greedy_tokens']}")

            ra = np.asarray(rc["logits"], dtype=np.float32)
            oa = np.asarray(oc["logits"], dtype=np.float32)
            if ra.shape != oa.shape:
                raise ValueError(f"{other_path}: logits shape mismatch on {key}: {ra.shape} != {oa.shape}")
            if not (np.all(np.isfinite(ra)) and np.all(np.isfinite(oa))):
                tol_failures.append(f"{key}: non-finite logits")
                continue

            diff = float(np.max(np.abs(ra - oa)))
            q = str(rc["quant"])
            if diff > max_by_quant[q]:
                max_by_quant[q] = diff
            if diff >= overall_max:
                overall_max = diff
                worst_case = key
            if not math.isfinite(diff) or diff > tol:
                tol_failures.append(f"{key}: max_abs_diff={diff:.3e} > {tol:.3e}")

        ok = (not sha_mismatches) and (not token_mismatches) and (not tol_failures)
        if not ok:
            all_ok = False

        reports.append(
            {
                "ref_label": ref.get("label", ref_path.name),
                "other_label": other.get("label", other_path.name),
                "ref_file": str(ref_path),
                "other_file": str(other_path),
                "cases_checked": len(expected_keys),
                "tol": tol,
                "overall_max_abs_diff": overall_max,
                "worst_case": worst_case,
                "max_abs_diff_by_quant": max_by_quant,
                "sha_mismatches": sha_mismatches,
                "token_mismatches": token_mismatches,
                "tol_failures": tol_failures,
                "pass": ok,
            }
        )

    return all_ok, reports


def run_calc_parity_batch(binary: Path, count: int = 2000, seed: int = 20261220) -> dict[str, Any]:
    """Verify --calc-eval-batch against calc.calc() on calc/vectors.jsonl + deterministic expressions."""
    binary = binary.resolve()
    if not binary.exists():
        raise FileNotFoundError(f"Binary not found: {binary}")

    vectors_path = REPO_ROOT / "calc" / "vectors.jsonl"
    vector_rows = [
        json.loads(line)
        for line in vectors_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    exprs: list[str] = [str(row["input"]) for row in vector_rows]

    rng = random.Random(seed)
    ops = ["+", "-", "*", "/"]
    funcs = ["sqrt", "cbrt", "abs", "sin", "cos", "tan", "exp", "ln", "log", "log2", "log10", "floor", "ceil"]
    for _ in range(count):
        kind = rng.randrange(5)
        if kind == 0:
            a = rng.randint(-10000, 10000)
            b = rng.randint(-10000, 10000)
            exprs.append(f"({a}){rng.choice(ops)}({b})")
        elif kind == 1:
            fn = rng.choice(funcs)
            x = round(rng.uniform(-50.0, 50.0), 4)
            exprs.append(f"{fn}({x})")
        elif kind == 2:
            n = rng.randint(-2, 175)
            exprs.append(f"{n}!")
        elif kind == 3:
            a = round(rng.uniform(-10.0, 10.0), 3)
            b = round(rng.uniform(-4.0, 4.0), 3)
            exprs.append(f"({a})**({b})")
        else:
            a = round(rng.uniform(-20.0, 20.0), 3)
            b = round(rng.uniform(-20.0, 20.0), 3)
            exprs.append(f"({a}*pi + {b}*e) / (1 + abs({a}))")

    py_outs = [ref_calc(e) for e in exprs]
    with tempfile.TemporaryDirectory(prefix="xlm_calc_parity_") as td_str:
        batch_path = Path(td_str) / "calc_batch.bin"
        with open(batch_path, "wb") as f:
            for e in exprs:
                raw = e.encode("utf-8")
                f.write(struct.pack("<I", len(raw)))
                f.write(raw)
        proc = subprocess.run(
            [str(binary), "--calc-eval-batch", str(batch_path)],
            capture_output=True,
            text=False,
            check=True,
        )
        if b"\r\n" in proc.stdout:
            raise RuntimeError("Unexpected CRLF in --calc-eval-batch stdout")
        c_outs = proc.stdout.decode("utf-8", errors="strict").splitlines()

    if len(c_outs) != len(exprs):
        raise RuntimeError(f"Expected {len(exprs)} calc lines, got {len(c_outs)}")

    mismatches: list[dict[str, str]] = []
    for e, co, po in zip(exprs, c_outs, py_outs):
        if co != po:
            mismatches.append({"expr": e, "c": co, "py": po})
            if len(mismatches) >= 10:
                break

    return {
        "binary": binary.name,
        "vectors_count": len(vector_rows),
        "generated_count": count,
        "total_checked": len(exprs),
        "mismatches": mismatches,
        "pass": len(mismatches) == 0,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Cross-platform logits dump and comparison (Contract W5).")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_dump = sub.add_parser("dump", help="Generate 3x3x3 logits JSON artifact from a runtime binary.")
    p_dump.add_argument("--bin", type=Path, required=True, help="Path to xlm binary.")
    p_dump.add_argument("--out", type=Path, required=True, help="Output JSON artifact path.")
    p_dump.add_argument("--threads", type=int, default=2, help="Thread count for inference (default: 2).")
    p_dump.add_argument("--label", type=str, default=None, help="Human-readable platform/target label.")

    p_cmp = sub.add_parser("compare", help="Compare one or more logits JSON artifacts against a reference.")
    p_cmp.add_argument("ref", type=Path, help="Reference JSON artifact (e.g. macOS run).")
    p_cmp.add_argument("others", type=Path, nargs="+", help="Other platform JSON artifact(s) to compare.")
    p_cmp.add_argument("--tol", type=float, default=DEFAULT_TOL, help="Max abs logit diff tolerance (default: 1e-4).")

    p_self = sub.add_parser("self-check", help="Run a local self-check (dump and compare against itself, plus optional second binary).")
    p_self.add_argument("--bin", type=Path, required=True, help="Primary xlm binary.")
    p_self.add_argument("--compare-bin", type=Path, default=None, help="Optional second local binary (e.g. xlm_portable).")
    p_self.add_argument("--threads", type=int, default=2, help="Thread count (default: 2).")
    p_self.add_argument("--tol", type=float, default=DEFAULT_TOL, help="Tolerance (default: 1e-4).")
    p_self.add_argument("--save-json", type=Path, default=None, help="Optional path to keep the primary JSON artifact.")

    p_calc = sub.add_parser("calc-parity", help="Run --calc-eval-batch parity check against calc.calc().")
    p_calc.add_argument("--bin", type=Path, required=True, help="Path to xlm binary.")
    p_calc.add_argument("--count", type=int, default=2000, help="Generated expression count beyond vectors.jsonl.")

    args = ap.parse_args()

    if args.cmd == "dump":
        art = dump_artifact(args.bin, args.out, threads=args.threads, label=args.label)
        print(
            f"XCHECK DUMP label={art['label']} binary={art['binary']} cases={art['n_cases']} "
            f"bytes={args.out.stat().st_size} selftest=\"{art['selftest']}\" out={args.out}"
        )
        return

    if args.cmd == "compare":
        ok, reports = compare_artifacts(args.ref, args.others, tol=args.tol)
        print(json.dumps({"pass": ok, "comparisons": reports}, indent=2))
        sys.exit(0 if ok else 1)

    if args.cmd == "self-check":
        with tempfile.TemporaryDirectory(prefix="xlm_xcheck_self_") as td_str:
            td = Path(td_str)
            p1 = args.save_json if args.save_json is not None else (td / "run1.json")
            p2 = td / "run2.json"
            art1 = dump_artifact(args.bin, p1, threads=args.threads, label=f"{args.bin.name}-t{args.threads}")
            dump_artifact(args.bin, p2, threads=args.threads, label=f"{args.bin.name}-t{args.threads}-repeat")
            others = [p2]
            if args.compare_bin is not None:
                p3 = td / "compare_bin.json"
                dump_artifact(
                    args.compare_bin,
                    p3,
                    threads=args.threads,
                    label=f"{args.compare_bin.name}-t{args.threads}",
                )
                others.append(p3)
            ok, reports = compare_artifacts(p1, others, tol=args.tol)
            print(
                json.dumps(
                    {
                        "pass": ok,
                        "primary_selftest": art1["selftest"],
                        "primary_cases": art1["n_cases"],
                        "comparisons": reports,
                    },
                    indent=2,
                )
            )
            sys.exit(0 if ok else 1)

    if args.cmd == "calc-parity":
        res = run_calc_parity_batch(args.bin, count=args.count)
        print(json.dumps(res, indent=2))
        sys.exit(0 if res["pass"] else 1)


if __name__ == "__main__":
    main()
