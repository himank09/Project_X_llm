"""C6 learning-rate sweep (fit guardrail: "run a short LR sweep before the full run").

  python -m train.sweep --plan train/configs/lr_sweep_m110.json [--dry-run]

For each learning rate, it runs a short training job (train/train.py, one subprocess
each, the same model, batch, and schedule shape as the base config, over a short
horizon) and records the final validation loss. Then it reruns the top `confirm_top`
learning rates with extra seeds and ranks them by mean validation loss.

Selection rule (stated, never silent):
  - The winner has the lowest mean val loss. If the runner-up is within one
    standard deviation (pooled across seeds), the LOWER learning rate is
    recommended, since it's safer for a run about 80x longer.
  - If the winner sits at either end of the swept range, there's no
    recommendation: the report says to extend the range.
  - A run that hits a non-finite loss is recorded as diverged. Any other failure
    stops the sweep (fail closed).
It never edits the base config; it prints the line to change.

Resumable: a finished run leaves summary.json and is skipped on relaunch.
Results: <out_root>/sweep.json and sweep.md.
"""

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MEASURED_TOK_S = {"D6": 10_396}  # C6 smoke run, 2026-12-20 (M6 GPU, mixed precision)


def run_one(base, lr, seed, plan, out_root, log):
    name = f"lr_{lr:.2e}_s{seed}"
    out = out_root / name
    summ = out / "summary.json"
    if summ.exists():
        return {"lr": lr, "seed": seed, **json.loads(summ.read_text()), "diverged": False, "reused": True}
    div = out / "DIVERGED.json"
    if div.exists():
        return {"lr": lr, "seed": seed, **json.loads(div.read_text())}
    cfg = dict(base)
    cfg.update({"out_dir": str(out), "lr": lr, "seed": seed, "max_steps": plan["steps"],
                "warmup_steps": plan["warmup_steps"], "eval_every": plan["eval_every"],
                "eval_windows": plan["eval_windows"], "ckpt_every": plan["steps"],
                "snapshot_every": 10 ** 9, "keep_last": 1, "log_every": plan.get("log_every", 10)})
    out.mkdir(parents=True, exist_ok=True)
    (out / "run_config.json").write_text(json.dumps(cfg, indent=2))
    t0 = time.time()
    with open(out / "train.log", "w") as fh:
        rc = subprocess.run([sys.executable, "-m", "train.train", "--config", str(out / "run_config.json")],
                            cwd=ROOT, stdout=fh, stderr=subprocess.STDOUT).returncode
    text = (out / "train.log").read_text()
    if rc != 0:
        if "non-finite" in text:
            rec = {"diverged": True, "final_val_loss": None, "wall_s": round(time.time() - t0, 1)}
            div.write_text(json.dumps(rec))
            log(f"  lr {lr:.2e} seed {seed}: DIVERGED (non-finite loss)")
            return {"lr": lr, "seed": seed, **rec}
        raise SystemExit(f"FAIL: run {name} exited {rc} without a divergence; see {out / 'train.log'}:\n{text[-800:]}")
    s = json.loads(summ.read_text())
    log(f"  lr {lr:.2e} seed {seed}: val {s['final_val_loss']:.4f} ({time.time() - t0:.0f}s)")
    return {"lr": lr, "seed": seed, **s, "diverged": False}


def select(results, lrs):
    """Rank LRs by mean final val loss over seeds. Returns the decision dict."""
    by = {}
    for r in results:
        by.setdefault(r["lr"], []).append(r)
    rows = []
    for lr in sorted(by):
        rs = by[lr]
        if any(r["diverged"] for r in rs):
            rows.append({"lr": lr, "n": len(rs), "mean": None, "std": None, "diverged": True})
            continue
        v = [r["final_val_loss"] for r in rs]
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else None
        rows.append({"lr": lr, "n": len(v), "mean": m, "std": sd, "diverged": False})
    ok = sorted((r for r in rows if not r["diverged"]), key=lambda r: r["mean"])
    if not ok:
        return {"rows": rows, "recommended_lr": None, "reason": "every learning rate diverged"}
    best = ok[0]
    lo, hi = min(lrs), max(lrs)
    if best["lr"] in (lo, hi):
        return {"rows": rows, "recommended_lr": None, "best_lr": best["lr"],
                "reason": f"best lr {best['lr']:.2e} is at the edge of the swept range; extend the range"}
    rec, reason = best["lr"], "lowest mean val loss"
    if len(ok) > 1:
        ru = ok[1]
        stds = [r["std"] for r in (best, ru) if r["std"] is not None]
        if stds:
            pooled = math.sqrt(sum(s * s for s in stds) / len(stds))
            if ru["mean"] - best["mean"] < pooled and ru["lr"] < best["lr"]:
                rec = ru["lr"]
                reason = (f"runner-up {ru['lr']:.2e} is within one std ({pooled:.4f}) of {best['lr']:.2e}; "
                          f"recommending the lower lr")
        else:
            reason += " (single seed: no noise estimate)"
    return {"rows": rows, "recommended_lr": rec, "best_lr": best["lr"], "reason": reason}


def confirm_until_stable(results, lrs, confirm_top, seeds, run_fn, log=print):
    """Confirm the top `confirm_top` learning rates with extra seeds, then keep confirming
    until the best and the recommended learning rate both have them.

    A confirmed lr's mean over 3 seeds tends to regress toward the average, while an unconfirmed
    lr keeps its single (possibly lucky) value, so without this an unconfirmed lr could win the
    final ranking (CCR finding, 2026-12-20). Bounded: each lr is confirmed at most once."""
    prim = select(results, lrs)
    ranked = [r["lr"] for r in sorted((r for r in prim["rows"] if not r["diverged"]), key=lambda r: r["mean"])]
    counts = {}
    for r in results:
        counts[r["lr"]] = counts.get(r["lr"], 0) + 1
    confirmed = {lr for lr, n in counts.items() if n > 1}  # already has extra seeds (e.g. before an edge extension)
    queue = ranked[:confirm_top]
    while True:
        for lr in queue:
            if lr in confirmed:
                continue
            for s in seeds:
                log(f"confirm lr {lr:.2e} seed {s}")
                results.append(run_fn(lr, s))
            confirmed.add(lr)
        decision = select(results, lrs)
        queue = [x for x in (decision.get("best_lr"), decision.get("recommended_lr"))
                 if x is not None and x not in confirmed and seeds]
        if not queue:
            return decision


def sweep_with_edge_rule(results, lrs, confirm_top, seeds, run_fn, seed0, log=print):
    """D22 (Himank, 2026-12-20): if the best lr is the smallest or largest tested, test ONE more lr
    one grid step beyond that edge, re-confirm, then stop and hand the result to Himank. Never
    extends twice. Returns (decision, lrs actually tested)."""
    decision = confirm_until_stable(results, lrs, confirm_top, seeds, run_fn, log)
    best = decision.get("best_lr")
    if decision["recommended_lr"] is not None or best is None or best not in (min(lrs), max(lrs)) or len(lrs) < 2:
        return decision, lrs
    if best == max(lrs):
        new, side = max(lrs) * (lrs[-1] / lrs[-2]), "high"
    else:
        new, side = min(lrs) / (lrs[1] / lrs[0]), "low"
    log(f"best lr {best:.2e} is at the {side} edge: testing one more lr {new:.2e} (D22)")
    results.append(run_fn(new, seed0))
    lrs2 = sorted(lrs + [new])
    decision = confirm_until_stable(results, lrs2, confirm_top, seeds, run_fn, log)
    decision["edge_extended"] = {"from_lr": best, "tested_lr": new, "side": side}
    decision["needs_himank"] = True
    if decision["recommended_lr"] is None and decision.get("best_lr") in (min(lrs2), max(lrs2)):
        decision["reason"] += "; already extended once (D22), so Himank decides whether to go further"
    else:
        decision["reason"] += f" (after one edge extension to {new:.2e}, D22; Himank reviews)"
    return decision, lrs2


def to_md(rep):
    L = ["# Learning-rate sweep\n", f"- Base config: `{rep['base_config']}`; {rep['steps']} steps x {rep['tokens_per_step']:,} tokens per run.",
         f"- Recommendation: **{rep['decision']['recommended_lr']}** ({rep['decision']['reason']}).",
         "- Short-horizon caveat: short sweeps tend to favor somewhat higher learning rates than a long run can tolerate.\n",
         "| lr | seeds | mean val loss | std | diverged |", "|---|---|---|---|---|"]
    for r in rep["decision"]["rows"]:
        f = lambda x: "-" if x is None else f"{x:.4f}"
        L.append(f"| {r['lr']:.2e} | {r['n']} | {f(r['mean'])} | {f(r['std'])} | {'yes' if r['diverged'] else ''} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    plan = json.loads(Path(a.plan).read_text())
    base = {k: v for k, v in json.loads((ROOT / plan["base"]).read_text()).items() if not k.startswith("_")}
    base.update(plan.get("base_overrides", {}))
    lrs = sorted(plan["lrs"])
    out_root = ROOT / plan["out_root"] if not Path(plan["out_root"]).is_absolute() else Path(plan["out_root"])
    tps = base["micro_batch"] * base["grad_accum"] * base["seq"]
    n_runs = len(lrs) + plan["confirm_top"] * len(plan["confirm_seeds"])  # plus len(confirm_seeds) per extra confirmation, if the ranking changes
    tok_s = MEASURED_TOK_S.get(base["model"])
    est = f"{n_runs * plan['steps'] * tps / tok_s / 3600:.1f} h (lower bound, at {tok_s:,} tok/s measured)" if tok_s else "unknown (no measured speed for this model)"
    log = lambda m: print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)
    log(f"plan: {len(lrs)} lrs {[f'{x:.1e}' for x in lrs]} + top {plan['confirm_top']} x seeds {plan['confirm_seeds']} "
        f"= {n_runs} runs of {plan['steps']} steps x {tps:,} tokens, plus {len(plan['confirm_seeds'])} more "
        f"for each extra confirmation if the ranking changes, and 1 more run (plus its confirmations) if the best "
        f"lr lands on an edge (D22). Estimated time: {est}")
    if a.dry_run:
        return None
    seed0 = base.get("seed", 0)
    results = []
    for i, lr in enumerate(lrs, 1):
        log(f"run {i}/{len(lrs)} (primary)")
        results.append(run_one(base, lr, seed0, plan, out_root, log))
    decision, lrs = sweep_with_edge_rule(results, lrs, plan["confirm_top"], plan["confirm_seeds"],
                                         lambda lr, s: run_one(base, lr, s, plan, out_root, log), seed0, log)
    rep = {"base_config": plan["base"], "steps": plan["steps"], "tokens_per_step": tps, "lrs": lrs,
           "runs": [{k: r.get(k) for k in ("lr", "seed", "final_val_loss", "final_gap", "diverged", "wall_s_this_session")} for r in results],
           "decision": decision}
    out_root.mkdir(parents=True, exist_ok=True)
    (out_root / "sweep.json").write_text(json.dumps(rep, indent=2))
    (out_root / "sweep.md").write_text(to_md(rep))
    log(f"decision: {decision['reason']}; recommended lr = {decision['recommended_lr']}")
    if decision["recommended_lr"] is not None:
        log(f'to apply, set "lr": {decision["recommended_lr"]} in {plan["base"]} (not done automatically)')
    return rep


if __name__ == "__main__":
    main()
