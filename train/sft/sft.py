"""C8: supervised fine-tuning (instruction tuning) from a pretrained snapshot.

  python -m train.sft.sft --config train/sft/configs/<name>.json [--set KEY=VALUE ...] [--stop-after-steps N]

Data: JSONL, one conversation per line:
  {"id": "...", "messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}, ...],
   "kind": "normal|refusal|lookalike", "source": "..."}
Rendered with train/sft/template.py; the loss counts assistant tokens only.

Guardrails ([C8] fit guardrail and rails):
  - The base snapshot is SHA-256 verified before loading; its model_config.json comes from its run.
  - At most max_epochs passes (default 3). Early stopping: evaluate every eval_every steps; each new
    best validation loss is saved as snapshots/step_N.safetensors (+ .sha256), and snapshots/best.json
    names the best one; stop after `patience` evaluations without improvement. An early stop is saved
    in the checkpoint, so rerunning the command doesn't train past it.
  - Overlap checks (fail closed): no user prompt may appear in both train and val, or match an eval
    bank prompt (whitespace- and case-normalized). Validation loss is also logged per `kind`
    (normal / refusal / lookalike), which C9 and D12 use.
  - A conversation longer than seq tokens is never silently truncated or dropped: the run refuses
    unless max_long_skip allows that many, and the skipped ids are listed in summary.json.
  - Resumable: checkpoints and data order work as in pretraining (order seeded by seed and epoch).
"""

import argparse
import hashlib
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

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from model.config import ModelConfig  # noqa: E402
from model.model import GPT, make_optimizer  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train import checkpoint  # noqa: E402
from train.sft.template import render  # noqa: E402
from train.train import Metrics  # noqa: E402
from train.shards import sha256_file  # noqa: E402

BUCKET = 64
EVAL_FILES = [ROOT / "eval" / "bank.jsonl", ROOT / "eval" / "dev.jsonl", ROOT / "eval" / "report.jsonl"]  # batches are padded to a multiple of this, which limits recompiles


@dataclass
class SFTConfig:
    base_run: str                # pretraining run dir (has model_config.json and snapshots/)
    base_snapshot: str           # e.g. snapshots/step_0008392.safetensors, relative to base_run
    tokenizer: str
    train_file: str
    val_file: str
    out_dir: str
    seq: int = 1024
    micro_batch: int = 16
    grad_accum: int = 4          # conversations per step = micro_batch * grad_accum
    max_epochs: float = 3.0
    lr: float = 3e-5             # placeholder; lower than pretraining ([C8])
    min_lr_ratio: float = 0.1
    warmup_steps: int = 50
    weight_decay: float = 0.0
    clip: float = 1.0
    seed: int = 0
    compute: str = "mixed"
    device: str = "gpu"
    eval_every: int = 100
    patience: int = 3
    log_every: int = 10
    ckpt_every: int = 100
    keep_last: int = 2
    max_long_skip: int = 0


FROZEN = ("base_run", "base_snapshot", "tokenizer", "train_file", "val_file", "seq", "micro_batch",
          "grad_accum", "max_epochs", "lr", "min_lr_ratio", "warmup_steps", "weight_decay", "clip",
          "seed", "compute", "max_long_skip")


class SFTError(RuntimeError):
    pass


def load_jsonl(path):
    rows = []
    # JSONL is newline-delimited: splitting with str.splitlines() would also break on
    # U+2028/U+2029/U+0085 inside a string and report a bogus parse error.
    for n, line in enumerate(Path(path).read_text().split("\n"), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise SFTError(f"{path}:{n}: not valid JSON ({e})") from e
    return rows


def _norm(text):
    return " ".join(text.split()).casefold()


def user_prompts(rows):
    return {_norm(m["content"]) for r in rows for m in r["messages"] if m.get("role") == "user"}


def overlap_check(train_rows, val_rows, eval_files):
    """Fail closed on train/val overlap or eval-bank prompts in SFT data (CCR finding)."""
    tv = user_prompts(train_rows) & user_prompts(val_rows)
    if tv:
        raise SFTError(f"{len(tv)} user prompts appear in both train and val (e.g. {sorted(tv)[0][:80]!r}); "
                       f"validation loss would not measure generalization")
    missing = [str(f) for f in eval_files if not Path(f).exists()]
    if missing:  # fail closed: no bank, no contamination check
        raise SFTError(f"eval files missing, so SFT data can't be checked against them: {missing}")
    bank = set()
    for f in eval_files:
        bank |= {_norm(json.loads(l)["prompt"]) for l in Path(f).read_text().split("\n") if l.strip()}
    sft = user_prompts(train_rows) | user_prompts(val_rows)
    hit = sft & bank
    # Also catch a bank prompt wrapped in extra text ("Q: <prompt>", "<prompt> Explain."). Short bank prompts
    # are left out of the containment test because they'd match ordinary text.
    long_bank = [b for b in bank if len(b) >= 40]
    hit |= {u for u in sft - hit if any(b in u for b in long_bank)}
    if hit:
        raise SFTError(f"{len(hit)} SFT user prompts match eval bank prompts (e.g. {sorted(hit)[0][:80]!r}); "
                       f"remove them or C9 scores are contaminated")


def encode_split(tok, rows, seq, name):
    """-> (list of (ids, mask, kind) that fit, list of ids that are too long). Fails on bad rows."""
    ok, long_ids = [], []
    seen = set()
    for r in rows:
        if r.get("id") in seen:
            raise SFTError(f"{name}: duplicate id {r.get('id')!r}")
        seen.add(r.get("id"))
        try:
            ids, mask = render(tok, r["messages"])
        except Exception as e:
            raise SFTError(f"{name}: conversation {r.get('id')!r}: {e}") from e
        if len(ids) > seq + 1:
            long_ids.append(r["id"])
        else:
            ok.append((ids, mask, r.get("kind", "normal")))
    return ok, long_ids


def pad_batch(examples, eos):
    """-> x, y, w arrays: inputs, targets, and loss weights (0 on padding and non-assistant tokens)."""
    L = max(len(ex[0]) - 1 for ex in examples)
    L = ((L + BUCKET - 1) // BUCKET) * BUCKET
    x = np.full((len(examples), L), eos, dtype=np.int32)
    y = np.full((len(examples), L), eos, dtype=np.int32)
    w = np.zeros((len(examples), L), dtype=np.float32)
    for i, (ids, mask, *_) in enumerate(examples):
        n = len(ids) - 1
        x[i, :n] = ids[:-1]
        y[i, :n] = ids[1:]
        w[i, :n] = mask[1:]
    return x, y, w


def masked_loss(model, x, y, w):
    """Mean cross-entropy over assistant tokens only (weights w), computed in fp32."""
    logits = model(x).astype(mx.float32)
    ce = nn.losses.cross_entropy(logits, y, reduction="none")
    return (ce * w).sum() / mx.maximum(w.sum(), 1.0)


def order(n, seed, epoch):
    return np.random.default_rng([seed, epoch]).permutation(n)


def lr_at(step, cfg, total):
    if step < cfg.warmup_steps:
        return cfg.lr * (step + 1) / cfg.warmup_steps
    p = (step - cfg.warmup_steps) / max(1, total - cfg.warmup_steps)
    floor = cfg.lr * cfg.min_lr_ratio
    return floor + (cfg.lr - floor) * 0.5 * (1 + math.cos(math.pi * min(1.0, p)))


def early_stop(history, patience):
    """history: validation losses in order. True when the last `patience` didn't beat the best before them."""
    if len(history) <= patience:
        return False
    best_before = min(history[:-patience])
    return min(history[-patience:]) >= best_before


def load_config(path, overrides):
    raw = {k: v for k, v in json.loads(Path(path).read_text()).items() if not k.startswith("_")}
    types = {f.name: f.type for f in fields(SFTConfig)}
    for item in overrides:
        k, v = item.split("=", 1)
        if k not in types:
            raise SystemExit(f"unknown config key {k!r}")
        raw[k] = types[k](v)
    return SFTConfig(**raw)


def run(cfg, stop_after=None):
    mx.set_default_device(mx.gpu if cfg.device == "gpu" else mx.cpu)
    out = Path(cfg.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    base = Path(cfg.base_run)
    snap = base / cfg.base_snapshot
    side = snap.parent / snap.name.replace(".safetensors", ".sha256")
    if not side.exists():
        raise SFTError(f"{snap}: no .sha256 sidecar; refusing to fine-tune from an unverified snapshot")
    if sha256_file(snap) != side.read_text().split()[0]:
        raise SFTError(f"{snap}: SHA-256 doesn't match its sidecar; refusing to load")
    mcfg = ModelConfig(**json.loads((base / "model_config.json").read_text()))
    tok = Tokenizer.load(cfg.tokenizer)
    if tok.vocab_size != mcfg.vocab_size:
        raise SFTError(f"tokenizer vocab {tok.vocab_size} != model vocab {mcfg.vocab_size}")
    if cfg.seq > mcfg.max_seq:
        raise SFTError(f"seq {cfg.seq} > model max_seq {mcfg.max_seq}")
    eos = tok.special_id("<|eos|>")

    train_rows, val_rows = load_jsonl(cfg.train_file), load_jsonl(cfg.val_file)
    overlap_check(train_rows, val_rows, EVAL_FILES)
    train_ex, train_long = encode_split(tok, train_rows, cfg.seq, "train")
    val_ex, val_long = encode_split(tok, val_rows, cfg.seq, "val")
    if len(train_long) + len(val_long) > cfg.max_long_skip:
        raise SFTError(f"{len(train_long)} train and {len(val_long)} val conversations exceed seq={cfg.seq} "
                       f"(e.g. {(train_long + val_long)[:3]}); max_long_skip={cfg.max_long_skip}. "
                       f"Raise seq, split them, or allow skipping explicitly.")
    if train_long or val_long:
        print(f"WARNING: skipping {len(train_long)} train and {len(val_long)} val conversations longer than seq "
              f"(allowed by max_long_skip={cfg.max_long_skip}); listed in summary.json", flush=True)
    per_step = cfg.micro_batch * cfg.grad_accum
    if len(train_ex) < per_step or len(val_ex) < 1:
        raise SFTError(f"too little data: {len(train_ex)} train (need >= {per_step}), {len(val_ex)} val")
    steps_per_epoch = len(train_ex) // per_step
    total = int(steps_per_epoch * cfg.max_epochs)
    data_hash = hashlib.sha256((sha256_file(cfg.train_file) + sha256_file(cfg.val_file)).encode()).hexdigest()

    dtype = mx.bfloat16 if cfg.compute == "mixed" else mx.float32
    model = GPT(mcfg, compute_dtype=dtype)
    model.load_weights(str(snap), strict=True)
    opt = make_optimizer(cfg.lr, cfg.weight_decay)
    opt.init(model.trainable_parameters())

    start, history, best = 0, [], None
    ck = checkpoint.latest(out / "ckpt")
    if ck is not None:
        meta = checkpoint.load(ck, model, opt)
        bad = [k for k in FROZEN if meta["config"].get(k) != getattr(cfg, k)]
        if bad:
            raise SystemExit(f"FAIL: resume config differs on {bad}; start a new out_dir instead")
        if meta["data_sha256"] != data_hash or meta["base_snapshot_sha256"] != sha256_file(snap):
            raise SystemExit("FAIL: SFT data or base snapshot changed since this run started")
        start, history, best = meta["step"], meta["val_history"], meta["best"]
        print(f"resumed from {ck.name} (verified): step {start}/{total}", flush=True)
        if meta.get("stopped_early") or early_stop(history, cfg.patience):
            print(f"this run already stopped early at step {start}; nothing to do", flush=True)
            return start
    else:
        (out / "config.json").write_text(json.dumps(asdict(cfg), indent=2))
        (out / "model_config.json").write_text(json.dumps(asdict(mcfg), indent=2))
    print(f"SFT: {len(train_ex)} train / {len(val_ex)} val conversations | {per_step} per step | "
          f"{steps_per_epoch} steps per pass | up to {total} steps ({cfg.max_epochs} passes)", flush=True)

    grad_fn = nn.value_and_grad(model, masked_loss)

    def batch_at(micro_index):
        epoch, k = divmod(micro_index * cfg.micro_batch, steps_per_epoch * per_step)
        idx = order(len(train_ex), cfg.seed, epoch)[k:k + cfg.micro_batch]
        return [train_ex[i] for i in idx]

    def evaluate():
        """-> (overall val loss, {kind: val loss}), both token-weighted over assistant tokens."""
        sums = {}
        for i in range(0, len(val_ex), cfg.micro_batch):
            chunk = val_ex[i:i + cfg.micro_batch]
            for kind in {k for *_, k in chunk}:
                sub = [e for e in chunk if e[2] == kind]
                x, y, w = pad_batch(sub, eos)
                l = masked_loss(model, mx.array(x), mx.array(y), mx.array(w))
                n, d = sums.get(kind, (0.0, 0.0))
                sums[kind] = (n + l.item() * float(w.sum()), d + float(w.sum()))
        total = sum(n for n, _ in sums.values()) / sum(d for _, d in sums.values())
        return total, {k: round(n / d, 5) for k, (n, d) in sorted(sums.items())}

    def save(step):
        meta = {"step": step, "config": asdict(cfg), "model_config": asdict(mcfg), "data_sha256": data_hash,
                "base_snapshot_sha256": sha256_file(snap), "val_history": history, "best": best,
                "stopped_early": stopped_early}
        checkpoint.save(out / "ckpt", step, model, opt, meta, cfg.keep_last)

    metrics = Metrics(out / "metrics.jsonl", start)  # drops records past the resumed step, tolerates a cut last line
    t0 = time.time()
    end = total if stop_after is None else min(total, stop_after)
    step, stopped_early = start, False
    while step < end:
        acc, loss_sum = None, 0.0
        for k in range(cfg.grad_accum):
            x, y, w = pad_batch(batch_at(step * cfg.grad_accum + k), eos)
            loss, g = grad_fn(model, mx.array(x), mx.array(y), mx.array(w))
            acc = g if acc is None else tree_map(mx.add, acc, g)
            mx.eval(acc, loss)
            loss_sum += loss.item()
        grads, gnorm = optim.clip_grad_norm(tree_map(lambda t: t / cfg.grad_accum, acc), max_norm=cfg.clip)
        lr = lr_at(step, cfg, total)
        opt.learning_rate = mx.array(lr, dtype=mx.float32)
        opt.update(model, grads)
        mx.eval(model.parameters(), opt.state, gnorm)
        loss = loss_sum / cfg.grad_accum
        if not math.isfinite(loss) or not math.isfinite(gnorm.item()):
            raise SystemExit(f"FAIL: non-finite loss {loss} at SFT step {step + 1}; no checkpoint written")
        step += 1
        if step % cfg.log_every == 0 or step == end:
            metrics.write({"type": "train", "step": step, "loss": round(loss, 5), "lr": lr,
                                      "grad_norm": round(gnorm.item(), 4), "elapsed_s": round(time.time() - t0, 1)})
            print(f"sft step {step}/{total} loss {loss:.4f} lr {lr:.2e}", flush=True)
        if step % cfg.eval_every == 0 or step == total:
            v, by_kind = evaluate()
            history.append(v)
            improved = best is None or v < best["val_loss"]
            if improved:
                best = {"step": step, "val_loss": v}
                checkpoint.save_snapshot(out / "snapshots", step, model)
                bp = out / "snapshots" / f"step_{step:07d}.safetensors"
                (out / "snapshots" / "best.json").write_text(json.dumps({**best, "file": bp.name}))
            metrics.write({"type": "val", "step": step, "val_loss": round(v, 5), "by_kind": by_kind,
                                      "best": improved})
            print(f"  val loss {v:.4f}{' (best)' if improved else ''}", flush=True)
            if early_stop(history, cfg.patience):
                stopped_early = True
        if step % cfg.ckpt_every == 0 or step == end or stopped_early:
            save(step)
        if stopped_early:
            print(f"early stop at step {step}: no improvement in {cfg.patience} evaluations", flush=True)
            break
    if step == total or stopped_early:
        summary = {"steps": step, "planned_steps": total, "stopped_early": stopped_early, "best": best,
                   "val_history": [round(v, 5) for v in history], "skipped_too_long": {"train": train_long, "val": val_long},
                   "train_conversations": len(train_ex), "val_conversations": len(val_ex)}
        (out / "summary.json").write_text(json.dumps(summary, indent=2))
        print("DONE " + json.dumps({k: summary[k] for k in ("steps", "stopped_early", "best")}), flush=True)
    return step


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--stop-after-steps", type=int)
    a = ap.parse_args()
    run(load_config(a.config, a.set), stop_after=a.stop_after_steps)


if __name__ == "__main__":
    main()
