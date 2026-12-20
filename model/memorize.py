"""C5 memorization check on the full D6 model (110M), end to end.

1. Train a throwaway BPE tokenizer (tokenizer/bpe.py, vocab 2048) on this
   project's own markdown docs. The real tokenizer comes later, from C1 data.
2. Take 8 fixed sequences of 256 tokens and train D6 in mixed precision
   (bias-corrected AdamW, gradient clipping 1.0) until loss < 0.01, at most 400 steps.
3. Check teacher-forced accuracy on those tokens (must be >= 99%).
4. Export to .xlm (f32), then have the C runtime greedily continue a 16-token
   prompt for 100 tokens. It must reproduce the memorized continuation exactly.
   No .vocab sidecar: the throwaway tokenizer has 2048 entries and the runtime
   (correctly) refuses a vocab that doesn't match the model's 32768. IDs are
   decoded in Python with the same tokenizer.

Writes results/c5_memorize.json and logs progress to stdout.
Usage: python -m model.memorize [--out-dir DIR]   (DIR holds the 440 MB .xlm)
"""

import argparse
import json
import math
import subprocess
import sys
import time
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from model.config import D6  # noqa: E402
from model.model import GPT, loss_fn, make_optimizer  # noqa: E402
from model.weights import to_w1_dict  # noqa: E402
from runtime import export as rt_export  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402

DOCS = ["PROJECT_NOTES.md", "SECURITY.md", "proposals/stage1_data.md", "contracts/D1_data.md", "contracts/W1_runtime.md"]
N_SEQ, SEQ = 8, 256
MAX_STEPS, TARGET_LOSS, LR, WARMUP = 400, 0.01, 3e-4, 10
PROMPT, GEN = 16, 100


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True, help="where to write the .xlm/.vocab (not the repo)")
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.time()

    texts = [(ROOT / d).read_text() for d in DOCS]
    tok = Tokenizer.train(texts, vocab_size=2048)
    ids = []
    for t in texts:
        ids.extend(tok.encode(t))
    need = N_SEQ * (SEQ + 1)
    if len(ids) < need:
        sys.exit(f"FAIL: only {len(ids)} tokens, need {need}")
    data = np.array(ids[:need], dtype=np.int32).reshape(N_SEQ, SEQ + 1)
    x, y = mx.array(data[:, :-1]), mx.array(data[:, 1:])
    print(f"tokenizer vocab {len(tok.vocab) if hasattr(tok, 'vocab') else 'n/a'}, corpus {len(ids)} tokens, using {need}", flush=True)

    model = GPT(D6, compute_dtype=mx.bfloat16, seed=0)
    opt = make_optimizer(lambda step: LR * mx.minimum(1.0, (step + 1) / WARMUP), weight_decay=0.0)
    lg = nn.value_and_grad(model, loss_fn)
    state = [model.state, opt.state]

    def step_fn(x, y):
        loss, grads = lg(model, x, y)
        grads, gnorm = optim.clip_grad_norm(grads, max_norm=1.0)
        opt.update(model, grads)
        return loss, gnorm

    losses, reached = [], None
    for step in range(MAX_STEPS):
        loss, gnorm = step_fn(x, y)
        mx.eval(loss, gnorm, state)
        losses.append(loss.item())
        if not math.isfinite(losses[-1]):
            sys.exit(f"FAIL: non-finite loss at step {step}")
        if step % 10 == 0 or losses[-1] < TARGET_LOSS:
            el = time.time() - t_start
            print(f"step {step+1}/{MAX_STEPS} loss {losses[-1]:.4f} gnorm {gnorm.item():.2f} elapsed {el:.0f}s", flush=True)
        if losses[-1] < TARGET_LOSS:
            reached = step + 1
            break

    pred = np.array(mx.argmax(model(x).astype(mx.float32), axis=-1))
    acc = float((pred == data[:, 1:]).mean())
    print(f"teacher-forced accuracy {acc:.4f}", flush=True)

    # End to end: export, then the C runtime continues a prompt.
    w = to_w1_dict(model)
    xlm = out_dir / "memorized.xlm"
    rt_export.export_xlm(w, xlm, quant="f32")
    stale = rt_export.sidecar_vocab_path(xlm)  # the runtime auto-discovers a sidecar; never let an old one in
    if stale.exists():
        print(f"WARNING: removing stale vocab sidecar {stale}", flush=True)
        stale.unlink()
    prompt = data[0, :PROMPT].tolist()
    truth = data[0, PROMPT:PROMPT + GEN].tolist()
    proc = subprocess.run([str(ROOT / "runtime" / "xlm"), str(xlm), "--ids", ",".join(map(str, prompt)),
                           "--steps", str(GEN), "--temp", "0", "--threads", "8"],
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        sys.exit(f"FAIL: runtime exited {proc.returncode}: {proc.stderr[-500:]}")
    print("runtime stdout (head):", proc.stdout[:600], flush=True)
    id_lines = [l for l in proc.stdout.splitlines() if l.startswith("ids: ")]
    if len(id_lines) != 1:
        sys.exit(f"FAIL: expected one 'ids: ' line from the runtime, got {len(id_lines)}")
    gen_ids = [int(s) for s in id_lines[0][len("ids: "):].split(",")]
    if len(gen_ids) != GEN:
        sys.exit(f"FAIL: runtime returned {len(gen_ids)} ids, expected {GEN}")
    match = sum(int(a == b) for a, b in zip(gen_ids or [], truth))

    result = dict(
        model_params=D6.param_count(), n_seq=N_SEQ, seq=SEQ, lr=LR, warmup=WARMUP, max_steps=MAX_STEPS,
        target_loss=TARGET_LOSS, steps_to_target=reached, loss_first=round(losses[0], 4),
        loss_last=round(losses[-1], 4), teacher_forced_acc=round(acc, 4),
        runtime_greedy_match=f"{match}/{GEN}" if gen_ids else "could not parse runtime ids",
        runtime_text_head=tok.decode(gen_ids[:40]) if gen_ids else None,
        truth_text_head=tok.decode(truth[:40]),
        wall_s=round(time.time() - t_start, 1),
        passed=bool(reached and acc >= 0.99 and gen_ids and match == GEN),
    )
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "c5_memorize.json").write_text(json.dumps(result, indent=2))
    print("RESULT " + json.dumps(result), flush=True)
    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
