"""Stage 0 seam check: the PyTorch and MLX models compute the same function.

Copies one set of fp32 weights into both models, feeds the same batch, and compares:
  1. logits at init (max abs difference),
  2. the loss over 10 AdamW steps, with MLX bias correction ON and OFF.

Exits non-zero if logits or the bias-corrected loss trajectory disagree.

Both frameworks run on the CPU. MLX 0.32.5's GPU "fp32" matmul and fused attention
have ~1e-3 relative error (TF32-like), measured 2026-12-19, while its CPU path matches
a float64 reference to ~2.5e-6. This check tests the math, so it uses the CPU.

Usage: python bench/parity_check.py
"""

import sys
from pathlib import Path

import mlx.core as mx
import mlx.nn as mnn
import mlx.optimizers as moptim
import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).parent))
import bench_mlx as BM  # noqa: E402
import bench_torch as BT  # noqa: E402
import common as C  # noqa: E402

SIZE = "XS"
BATCH, SEQ, STEPS = 4, 256, 10
LOGIT_TOL = 1e-3
LOSS_TOL = 1e-3


def mlx_losses(cfg, weights, x_np, y_np, bias_correction):
    model = BM.GPT(cfg, C.VOCAB)
    model.load_weights(weights)
    opt = moptim.AdamW(learning_rate=C.LR, bias_correction=bias_correction)
    x, y = mx.array(x_np), mx.array(y_np)

    def loss_fn(m):
        return mnn.losses.cross_entropy(m(x), y, reduction="mean")

    lg = mnn.value_and_grad(model, loss_fn)
    out = []
    for _ in range(STEPS):
        loss, grads = lg(model)
        opt.update(model, grads)
        mx.eval(loss, model.parameters(), opt.state)
        out.append(loss.item())
    return out, model


def main():
    cfg = C.SIZES[SIZE]
    mx.set_default_device(mx.cpu)
    torch.manual_seed(0)
    dev = torch.device("cpu")
    tmodel = BT.GPT(cfg, C.VOCAB, SEQ, dev).to(dev)
    weights = [(k, mx.array(v.detach().cpu().numpy())) for k, v in tmodel.state_dict().items()]

    rng = np.random.default_rng(0)
    data = rng.integers(0, C.VOCAB, (BATCH, SEQ + 1), dtype=np.int64)
    x_np, y_np = data[:, :-1], data[:, 1:]
    xt, yt = torch.from_numpy(x_np).to(dev), torch.from_numpy(y_np).to(dev)

    # 1. Logits at init.
    probe = BM.GPT(cfg, C.VOCAB)
    probe.load_weights(weights)
    with torch.no_grad():
        t_logits = tmodel(xt).cpu().numpy()
    m_logits = np.array(probe(mx.array(x_np)))
    logit_diff = float(np.abs(t_logits - m_logits).max())

    # 2. Loss trajectories.
    opt = torch.optim.AdamW(tmodel.parameters(), lr=C.LR)
    t_losses = []
    for _ in range(STEPS):
        loss = F.cross_entropy(tmodel(xt).view(-1, C.VOCAB), yt.reshape(-1))
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        t_losses.append(loss.item())
    m_on, _ = mlx_losses(cfg, weights, x_np, y_np, bias_correction=True)
    m_off, _ = mlx_losses(cfg, weights, x_np, y_np, bias_correction=False)

    print(f"logits max abs diff at init: {logit_diff:.2e} (tol {LOGIT_TOL})")
    print(f"{'step':>4} {'torch':>9} {'mlx bc=on':>10} {'mlx bc=off':>11}")
    for i in range(STEPS):
        print(f"{i:>4} {t_losses[i]:>9.4f} {m_on[i]:>10.4f} {m_off[i]:>11.4f}")
    worst_on = max(abs(a - b) for a, b in zip(t_losses, m_on))
    worst_off = max(abs(a - b) for a, b in zip(t_losses, m_off))
    print(f"max |torch - mlx| loss: bias_correction on {worst_on:.2e}, off {worst_off:.2e} (tol {LOSS_TOL})")

    ok = logit_diff <= LOGIT_TOL and worst_on <= LOSS_TOL
    print("PARITY OK" if ok else "PARITY FAILED")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
