"""Stage 0: MLX training-throughput benchmark.

Usage: python bench/bench_mlx.py --size M --dtype bf16
"""

import argparse
import math
import sys
import time
from functools import partial
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim

sys.path.insert(0, str(Path(__file__).parent))
import common as C  # noqa: E402


def _mem_fn(name):
    """MLX moved the memory API from mx.metal.* to mx.* in newer releases."""
    fn = getattr(mx, name, None) or getattr(mx.metal, name, None)
    if fn is None:
        raise RuntimeError(f"MLX has no {name} API")
    return fn


class Linear(nn.Linear):
    """Linear that computes in the input's dtype. With fp32 weights and bf16 inputs,
    this gives mixed precision: fp32 master weights, bf16 matmuls, fp32 gradients."""

    def __call__(self, x):
        return x @ self.weight.astype(x.dtype).T


class RMSNorm(nn.RMSNorm):
    def __call__(self, x):
        return mx.fast.rms_norm(x, self.weight.astype(x.dtype), self.eps)


class Block(nn.Module):
    def __init__(self, d, n_heads, ffn):
        super().__init__()
        self.n_heads = n_heads
        self.norm1 = RMSNorm(d, eps=1e-5)
        self.qkv = Linear(d, 3 * d, bias=False)
        self.proj = Linear(d, d, bias=False)
        self.norm2 = RMSNorm(d, eps=1e-5)
        self.w1 = Linear(d, ffn, bias=False)
        self.w3 = Linear(d, ffn, bias=False)
        self.w2 = Linear(ffn, d, bias=False)
        self.rope = nn.RoPE(d // n_heads, traditional=False, base=10000)

    def __call__(self, x):
        B, T, D = x.shape
        hd = D // self.n_heads
        q, k, v = mx.split(self.qkv(self.norm1(x)), 3, axis=-1)
        q, k, v = (t.reshape(B, T, self.n_heads, hd).transpose(0, 2, 1, 3) for t in (q, k, v))
        q, k = self.rope(q), self.rope(k)
        att = mx.fast.scaled_dot_product_attention(q, k, v, scale=hd**-0.5, mask="causal")
        x = x + self.proj(att.transpose(0, 2, 1, 3).reshape(B, T, D))
        h = self.norm2(x)
        return x + self.w2(nn.silu(self.w1(h)) * self.w3(h))


class GPT(nn.Module):
    def __init__(self, cfg, vocab, compute_dtype=mx.float32):
        super().__init__()
        self.compute_dtype = compute_dtype
        self.emb = nn.Embedding(vocab, cfg["d"])
        self.emb.weight = mx.random.normal((vocab, cfg["d"])) * C.EMB_INIT_STD
        self.blocks = [Block(cfg["d"], cfg["H"], cfg["ffn"]) for _ in range(cfg["L"])]
        self.norm = RMSNorm(cfg["d"], eps=1e-5)

    def __call__(self, idx):
        x = self.emb(idx).astype(self.compute_dtype)
        for blk in self.blocks:
            x = blk(x)
        x = self.norm(x)
        return x @ self.emb.weight.astype(x.dtype).T  # tied output head


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", required=True, choices=list(C.SIZES))
    ap.add_argument("--dtype", required=True, choices=["fp32", "bf16", "mixed"])
    args = ap.parse_args()

    cfg = C.SIZES[args.size]
    mx.random.seed(0)
    # fp32: everything fp32. bf16: pure bf16 (weights, grads, and Adam state).
    # mixed: fp32 weights and Adam state, bf16 compute (the realistic training setup).
    compute = mx.float32 if args.dtype == "fp32" else mx.bfloat16
    model = GPT(cfg, C.VOCAB, compute_dtype=compute)
    if args.dtype == "bf16":
        model.set_dtype(mx.bfloat16)
    mx.eval(model.parameters())

    opt = optim.AdamW(learning_rate=C.LR)
    opt.init(model.trainable_parameters())

    def loss_fn(m, x, y):
        logits = m(x).astype(mx.float32)
        return nn.losses.cross_entropy(logits, y, reduction="mean")

    loss_and_grad = nn.value_and_grad(model, loss_fn)
    state = [model.state, opt.state]

    @partial(mx.compile, inputs=state, outputs=state)
    def step(x, y):
        loss, grads = loss_and_grad(model, x, y)
        opt.update(model, grads)
        return loss

    # One fixed batch, repeated: throughput is unaffected, and a falling loss proves gradients flow.
    data = mx.random.randint(0, C.VOCAB, (C.BATCH, C.SEQ + 1))
    x, y = data[:, :-1], data[:, 1:]
    mx.eval(x, y)

    _mem_fn("reset_peak_memory")()
    losses, times = [], []
    for i in range(C.WARMUP_STEPS + C.MEASURE_STEPS):
        t0 = time.perf_counter()
        loss = step(x, y)
        mx.eval(loss, state)
        dt = time.perf_counter() - t0
        losses.append(loss.item())
        if i >= C.WARMUP_STEPS:
            times.append(dt)
        if not math.isfinite(losses[-1]):
            sys.exit(f"FAIL: non-finite loss {losses[-1]} at step {i}")

    C.emit(C.summarize(times, cfg, dict(
        framework="mlx",
        framework_version=mx.__version__,
        size=args.size,
        dtype={"bf16": "bf16-pure", "mixed": "mixed-fp32w-bf16c"}.get(args.dtype, args.dtype),
        compiled=True,
        peak_mem_gb=round(_mem_fn("get_peak_memory")() / 2**30, 2),
        peak_mem_note="MLX peak memory counter since reset",
        loss_first=round(losses[0], 4),
        loss_last=round(losses[-1], 4),
        loss_expected_at_init=round(math.log(C.VOCAB), 4),
        notes=[],
    )))


if __name__ == "__main__":
    main()
