"""C6 pretraining loop (MLX).

  python -m train.train --config train/configs/m110.json [--set key=value ...]
                        [--stop-after-steps N]

- Resumes automatically from <out_dir>/ckpt/latest. The checkpoint is SHA-256
  verified first (S1-C), and the run config and data manifest must match.
- Data order is a pure function of (seed, step), so a resumed run continues with
  exactly the batches an uninterrupted run would have seen.
- Linear warmup, then cosine decay to min_lr_ratio * lr. Gradient clipping.
  AdamW with bias correction; weight decay on matrices only.
- Logs progress with ETA to stdout and every metric to <out_dir>/metrics.jsonl.
  Validation loss and the train/val gap at every eval (fit guardrails).
- Fails closed: a non-finite loss stops the run without writing a checkpoint, and
  the run refuses to start if it would make more than max_epochs passes.
"""

import argparse
import json
import math
import sys
import time
from dataclasses import asdict, dataclass, fields
from functools import partial
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
import numpy as np
from mlx.utils import tree_map

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from model.config import D6, TINY, ModelConfig  # noqa: E402
from model.model import GPT, loss_fn, make_optimizer  # noqa: E402
from train import checkpoint  # noqa: E402
from train.data import TrainBatches, val_batches, val_source_map  # noqa: E402
from train.shards import manifest_sha256  # noqa: E402


@dataclass
class RunConfig:
    data_dir: str
    out_dir: str
    model: str = "D6"            # D6 or TINY; vocab_size always comes from the data manifest
    seq: int = 1024
    micro_batch: int = 8
    grad_accum: int = 32         # tokens per step = micro_batch * grad_accum * seq
    total_tokens: int = 2_200_000_000
    max_steps: int = 0           # > 0 overrides total_tokens
    lr: float = 6e-4
    min_lr_ratio: float = 0.1
    warmup_steps: int = 200
    weight_decay: float = 0.1
    clip: float = 1.0
    seed: int = 0
    compute: str = "mixed"       # mixed (fp32 weights, bf16 math) or fp32
    device: str = "gpu"
    max_epochs: float = 4.0      # fit guardrail: at most 4 passes over the corpus
    eval_windows: int = 512
    log_every: int = 10
    eval_every: int = 250
    ckpt_every: int = 100
    keep_last: int = 3
    snapshot_every: int = 1000
    # Recovery knobs for resuming after a spike or NaN (not FROZEN, but changing them on resume needs
    # an --override-reason, which is recorded in metrics.jsonl and every later checkpoint).
    lr_scale: float = 1.0        # multiplies the whole schedule from the resume point on
    skip_micro_batches: int = 0  # shifts the data stream forward, skipping the batches that blew up

    @property
    def tokens_per_step(self):
        return self.micro_batch * self.grad_accum * self.seq

    @property
    def steps(self):
        return self.max_steps if self.max_steps > 0 else self.total_tokens // self.tokens_per_step


# Changing any of these mid-run would silently change what is being trained.
FROZEN = ("data_dir", "model", "seq", "micro_batch", "grad_accum", "total_tokens", "max_steps",
          "lr", "min_lr_ratio", "warmup_steps", "weight_decay", "clip", "seed", "compute",
          "eval_windows")


def lr_at(step, cfg):
    """Learning rate for optimizer step `step` (0-based)."""
    if step < cfg.warmup_steps:
        return cfg.lr * (step + 1) / cfg.warmup_steps
    progress = (step - cfg.warmup_steps) / max(1, cfg.steps - cfg.warmup_steps)
    floor = cfg.lr * cfg.min_lr_ratio
    return floor + (cfg.lr - floor) * 0.5 * (1 + math.cos(math.pi * min(1.0, progress)))


def load_config(path, overrides):
    raw = json.loads(Path(path).read_text()) if path else {}
    raw = {k: v for k, v in raw.items() if not k.startswith("_")}
    types = {f.name: f.type for f in fields(RunConfig)}
    for item in overrides:
        k, v = item.split("=", 1)
        if k not in types:
            raise SystemExit(f"unknown config key {k!r}")
        raw[k] = types[k](v)
    return RunConfig(**raw)


def read_metrics_lines(path):
    """Non-empty lines of metrics.jsonl. A last line cut off by a crash mid-write is dropped with a
    WARNING; an unreadable line anywhere else is corruption and fails."""
    lines = [l for l in Path(path).read_text().splitlines() if l.strip()]
    for k, l in enumerate(lines):
        try:
            json.loads(l)
        except json.JSONDecodeError:
            if k == len(lines) - 1:
                print(f"WARNING: dropping truncated last line of {path}: {l[:80]!r}", flush=True)
                return lines[:-1]
            raise SystemExit(f"FAIL: {path} line {k + 1} is not valid JSON (not the last line, so not a cut-off write)")
    return lines


class Metrics:
    """metrics.jsonl keyed by step: on resume, entries after the resumed step are dropped."""

    def __init__(self, path, resume_step):
        self.path = Path(path)
        if self.path.exists():
            self.path.write_text("".join(l + "\n" for l in read_metrics_lines(self.path)
                                         if json.loads(l)["step"] <= resume_step))

    def write(self, rec):
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")


def fmt_dur(s):
    s = int(s)
    return f"{s // 86400}d{s % 86400 // 3600:02d}h{s % 3600 // 60:02d}m" if s >= 86400 else f"{s // 3600}h{s % 3600 // 60:02d}m{s % 60:02d}s"


OVERRIDABLE = ("lr_scale", "skip_micro_batches")


def run(cfg, stop_after=None, override_reason=None):
    mx.set_default_device(mx.gpu if cfg.device == "gpu" else mx.cpu)
    out = Path(cfg.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data = TrainBatches(cfg.data_dir, cfg.seq, cfg.micro_batch, cfg.seed)
    vocab = data.manifest["vocab_size"]
    base = {"D6": D6, "TINY": TINY}[cfg.model]
    mcfg = ModelConfig(**{**asdict(base), "vocab_size": vocab, "max_seq": max(base.max_seq, cfg.seq)})
    data_hash = manifest_sha256(cfg.data_dir)

    total_steps = cfg.steps
    epochs = (total_steps * cfg.grad_accum + cfg.skip_micro_batches) * cfg.micro_batch * cfg.seq / data.tokens_per_epoch
    if epochs > cfg.max_epochs:
        raise SystemExit(f"FAIL: {total_steps} steps = {epochs:.2f} passes over the data, above max_epochs={cfg.max_epochs}")
    vals = val_batches(cfg.data_dir, cfg.seq, cfg.micro_batch, cfg.eval_windows)
    src_map = val_source_map(cfg.data_dir, cfg.seq, len(vals) * cfg.micro_batch)

    dtype = mx.bfloat16 if cfg.compute == "mixed" else mx.float32
    model = GPT(mcfg, compute_dtype=dtype, seed=cfg.seed)
    opt = make_optimizer(cfg.lr, cfg.weight_decay)
    opt.init(model.trainable_parameters())

    start_step, overrides = 0, []
    ck = checkpoint.latest(out / "ckpt")
    if ck is not None:
        meta = checkpoint.load(ck, model, opt)
        bad = [k for k in FROZEN if meta["config"].get(k) != getattr(cfg, k)]
        if bad:
            raise SystemExit(f"FAIL: resume config differs on {bad}; start a new out_dir instead")
        if meta["data_manifest_sha256"] != data_hash:
            raise SystemExit("FAIL: data manifest changed since this run started")
        if meta.get("model_config") != asdict(mcfg):
            raise SystemExit("FAIL: model config differs from the checkpoint's; start a new out_dir instead")
        start_step, overrides = meta["step"], meta.get("overrides", [])
        changed = {k: (meta["config"].get(k, getattr(RunConfig, k)), getattr(cfg, k)) for k in OVERRIDABLE
                   if meta["config"].get(k, getattr(RunConfig, k)) != getattr(cfg, k)}
        if changed and not override_reason:
            raise SystemExit(f"FAIL: resuming with changed {changed} needs --override-reason \"...\" (it is recorded)")
        if changed:
            overrides.append({"at_step": start_step, "changed": changed, "reason": override_reason,
                              "time": time.strftime("%Y-%m-%d %H:%M:%S %Z")})
            print(f"WARNING: override at step {start_step}: {changed}; reason: {override_reason}", flush=True)
        print(f"resumed from {ck.name} (verified): step {start_step}/{total_steps}", flush=True)
    else:
        (out / "config.json").write_text(json.dumps(asdict(cfg), indent=2))
        (out / "model_config.json").write_text(json.dumps(asdict(mcfg), indent=2))  # read by C9 evals
    metrics = Metrics(out / "metrics.jsonl", start_step)
    if overrides and overrides[-1]["at_step"] == start_step and ck is not None:
        metrics.write({"type": "override", "step": start_step, **overrides[-1]})
    n_params = mcfg.param_count()
    print(f"model {cfg.model} {n_params:,} params | vocab {vocab} | {total_steps} steps x "
          f"{cfg.tokens_per_step:,} tokens = {total_steps * cfg.tokens_per_step / 1e9:.3f}B tokens "
          f"({epochs:.2f} passes) | device {cfg.device} {cfg.compute}", flush=True)

    grad_fn = nn.value_and_grad(model, loss_fn)

    # nn.value_and_grad writes the traced parameters back into the model, so the
    # model state must be declared as an output too, or tracers leak into it.
    @partial(mx.compile, inputs=model.state, outputs=model.state)
    def micro(x, y):
        return grad_fn(model, x, y)

    @partial(mx.compile, inputs=model.state)
    def eval_loss(x, y):
        return loss_fn(model, x, y)

    @partial(mx.compile, inputs=model.state)
    def eval_token_losses(x, y):
        return nn.losses.cross_entropy(model(x).astype(mx.float32), y, reduction="none")

    def evaluate():
        """-> (val loss, extras). With per-source data, extras has per-source loss and bits per byte."""
        if src_map is None:
            tot = mx.array(0.0)
            for b in vals:
                tot = tot + eval_loss(mx.array(b[:, :-1]), mx.array(b[:, 1:]))
            return (tot / len(vals)).item(), {}
        names, smap, bpt = src_map
        nll, cnt = np.zeros(len(names)), np.zeros(len(names))
        for k, b in enumerate(vals):
            tl = np.array(eval_token_losses(mx.array(b[:, :-1]), mx.array(b[:, 1:])), dtype=np.float64)
            sm = smap[k * cfg.micro_batch:(k + 1) * cfg.micro_batch]
            nll += np.bincount(sm.ravel(), weights=tl.ravel(), minlength=len(names))
            cnt += np.bincount(sm.ravel(), minlength=len(names))
        v = float(nll.sum() / cnt.sum())
        by = {n: round(float(nll[i] / cnt[i]), 5) for i, n in enumerate(names) if cnt[i]}
        ex = {"val_by_source": by}
        if all(bpt.get(n) for i, n in enumerate(names) if cnt[i]):  # bits per byte: comparable across tokenizers
            ln2 = math.log(2)
            ex["val_bpb_by_source"] = {n: round(float(nll[i] / (ln2 * cnt[i] * bpt[n])), 5) for i, n in enumerate(names) if cnt[i]}
            ex["val_bpb"] = round(float(nll.sum() / (ln2 * sum(cnt[i] * bpt[n] for i, n in enumerate(names) if cnt[i]))), 5)
        return v, ex

    def save(step):
        meta = {"step": step, "tokens_seen": step * cfg.tokens_per_step, "config": asdict(cfg),
                "model_config": asdict(mcfg), "data_manifest_sha256": data_hash, "overrides": overrides}
        checkpoint.save(out / "ckpt", step, model, opt, meta, cfg.keep_last)

    mx.reset_peak_memory()
    t0, window_t0, window_tokens = time.time(), time.time(), 0
    recent = []
    end = total_steps if stop_after is None else min(total_steps, stop_after)
    step = start_step
    while step < end:
        acc, loss_sum = None, mx.array(0.0)
        for k in range(cfg.grad_accum):
            b = data.get(step * cfg.grad_accum + k + cfg.skip_micro_batches)
            loss, g = micro(mx.array(b[:, :-1]), mx.array(b[:, 1:]))
            acc = g if acc is None else tree_map(mx.add, acc, g)
            loss_sum = loss_sum + loss
            mx.eval(acc, loss_sum)
        grads = tree_map(lambda t: t / cfg.grad_accum, acc)
        grads, gnorm = optim.clip_grad_norm(grads, max_norm=cfg.clip)
        lr = lr_at(step, cfg) * cfg.lr_scale
        opt.learning_rate = mx.array(lr, dtype=mx.float32)
        opt.update(model, grads)
        mx.eval(model.parameters(), opt.state, gnorm)
        loss = loss_sum.item() / cfg.grad_accum
        if not math.isfinite(loss) or not math.isfinite(gnorm.item()):
            raise SystemExit(f"FAIL: non-finite loss {loss} or grad norm at step {step + 1}; "
                             f"no checkpoint written. Resume from the last verified checkpoint.")
        step += 1
        window_tokens += cfg.tokens_per_step
        recent = (recent + [loss])[-50:]
        if step > cfg.warmup_steps and len(recent) >= 20 and loss > 1.5 * float(np.median(recent[:-1])):
            print(f"WARNING: loss spike at step {step}: {loss:.4f} vs recent median {np.median(recent[:-1]):.4f}", flush=True)

        if step % cfg.log_every == 0 or step == end:
            now = time.time()
            tok_s = window_tokens / (now - window_t0)
            eta = (total_steps - step) * cfg.tokens_per_step / tok_s
            metrics.write({"type": "train", "step": step, "tokens": step * cfg.tokens_per_step,
                           "loss": round(loss, 5), "lr": lr, "grad_norm": round(gnorm.item(), 4),
                           "tok_s": round(tok_s, 1), "elapsed_s": round(now - t0, 1),
                           "epochs": round(data.epochs_at(step * cfg.grad_accum + cfg.skip_micro_batches), 4),
                           "peak_mem_gb": round(mx.get_peak_memory() / 1e9, 2)})
            print(f"step {step}/{total_steps} ({100 * step / total_steps:.1f}%) loss {loss:.4f} lr {lr:.2e} "
                  f"gnorm {gnorm.item():.2f} {tok_s:,.0f} tok/s ETA {fmt_dur(eta)}", flush=True)
            window_t0, window_tokens = time.time(), 0
        if step % cfg.eval_every == 0 or step == total_steps:
            v, ex = evaluate()
            tr = float(np.mean(recent[-10:]))
            metrics.write({"type": "val", "step": step, "val_loss": round(v, 5),
                           "train_loss_recent": round(tr, 5), "gap": round(v - tr, 5), **ex})
            print(f"  val loss {v:.4f} | train (last 10) {tr:.4f} | gap {v - tr:+.4f}"
                  + (f" | bpb {ex['val_bpb']:.4f}" if "val_bpb" in ex else ""), flush=True)
            if ex.get("val_by_source"):
                print("    by source: " + ", ".join(f"{k} {x:.3f}" for k, x in ex["val_by_source"].items()), flush=True)
            window_t0, window_tokens = time.time(), 0  # don't count eval time in tok/s
        if step % cfg.ckpt_every == 0 or step == end:
            save(step)
        if step % cfg.snapshot_every == 0 or step == total_steps:
            checkpoint.save_snapshot(out / "snapshots", step, model)

    if step == total_steps:
        vals_hist = [json.loads(l) for l in read_metrics_lines(out / "metrics.jsonl")]
        vals_hist = [r for r in vals_hist if r["type"] == "val"]
        summary = {"steps": step, "tokens": step * cfg.tokens_per_step, "final_val_loss": vals_hist[-1]["val_loss"],
                   "final_gap": vals_hist[-1]["gap"],
                   "val_loss_last3": [r["val_loss"] for r in vals_hist[-3:]],
                   "val_still_falling": len(vals_hist) >= 3 and vals_hist[-1]["val_loss"] < vals_hist[-3]["val_loss"] - 0.01,
                   "wall_s_this_session": round(time.time() - t0, 1)}
        (out / "summary.json").write_text(json.dumps(summary, indent=2))
        print("DONE " + json.dumps(summary), flush=True)
    return step


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    ap.add_argument("--stop-after-steps", type=int)
    ap.add_argument("--override-reason", help="required to resume with changed lr_scale or skip_micro_batches; recorded")
    a = ap.parse_args()
    run(load_config(a.config, a.set), a.stop_after_steps, a.override_reason)


if __name__ == "__main__":
    main()
