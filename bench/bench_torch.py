"""Stage 0: PyTorch (MPS) training-throughput benchmark.

Usage: python bench/bench_torch.py --size M --dtype bf16
"""

import argparse
import math
import sys
import time
from pathlib import Path

import torch
import torch.nn as nn
import torch.nn.functional as F

sys.path.insert(0, str(Path(__file__).parent))
import common as C  # noqa: E402


def rope_tables(seq, head_dim, device, base=10000.0):
    inv_freq = 1.0 / (base ** (torch.arange(0, head_dim, 2, device=device).float() / head_dim))
    angles = torch.outer(torch.arange(seq, device=device).float(), inv_freq)  # (T, hd/2)
    return angles.cos(), angles.sin()


def apply_rope(x, cos, sin):
    # Half-split (non-interleaved) layout, matching MLX's traditional=False.
    half = x.shape[-1] // 2
    x1, x2 = x[..., :half], x[..., half:]
    return torch.cat([x1 * cos - x2 * sin, x1 * sin + x2 * cos], dim=-1)


class Block(nn.Module):
    def __init__(self, d, n_heads, ffn):
        super().__init__()
        self.n_heads = n_heads
        self.norm1 = nn.RMSNorm(d, eps=1e-5)
        self.qkv = nn.Linear(d, 3 * d, bias=False)
        self.proj = nn.Linear(d, d, bias=False)
        self.norm2 = nn.RMSNorm(d, eps=1e-5)
        self.w1 = nn.Linear(d, ffn, bias=False)
        self.w3 = nn.Linear(d, ffn, bias=False)
        self.w2 = nn.Linear(ffn, d, bias=False)

    def forward(self, x, cos, sin):
        B, T, D = x.shape
        hd = D // self.n_heads
        q, k, v = self.qkv(self.norm1(x)).split(D, dim=-1)
        q, k, v = (t.view(B, T, self.n_heads, hd).transpose(1, 2) for t in (q, k, v))
        q, k = apply_rope(q, cos, sin), apply_rope(k, cos, sin)
        att = F.scaled_dot_product_attention(q, k, v, is_causal=True)
        x = x + self.proj(att.transpose(1, 2).reshape(B, T, D))
        h = self.norm2(x)
        return x + self.w2(F.silu(self.w1(h)) * self.w3(h))


class GPT(nn.Module):
    def __init__(self, cfg, vocab, seq, device):
        super().__init__()
        self.emb = nn.Embedding(vocab, cfg["d"])
        nn.init.normal_(self.emb.weight, std=C.EMB_INIT_STD)
        self.blocks = nn.ModuleList(Block(cfg["d"], cfg["H"], cfg["ffn"]) for _ in range(cfg["L"]))
        self.norm = nn.RMSNorm(cfg["d"], eps=1e-5)
        cos, sin = rope_tables(seq, cfg["d"] // cfg["H"], device)
        self.register_buffer("cos", cos, persistent=False)
        self.register_buffer("sin", sin, persistent=False)

    def forward(self, idx):
        x = self.emb(idx)
        for blk in self.blocks:
            x = blk(x, self.cos, self.sin)
        return self.norm(x) @ self.emb.weight.T  # tied output head


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", required=True, choices=list(C.SIZES))
    ap.add_argument("--dtype", required=True, choices=["fp32", "bf16"])
    args = ap.parse_args()

    if not torch.backends.mps.is_available():
        sys.exit("FAIL: MPS backend not available")
    dev = torch.device("mps")
    cfg = C.SIZES[args.size]
    torch.manual_seed(0)
    model = GPT(cfg, C.VOCAB, C.SEQ, dev).to(dev)

    notes = []
    try:
        opt = torch.optim.AdamW(model.parameters(), lr=C.LR, fused=True)
        fused = True
    except (RuntimeError, ValueError, TypeError) as e:
        print(f"WARNING: fused AdamW unavailable on MPS ({e}); using the default implementation", file=sys.stderr)
        notes.append("adamw_not_fused")
        opt = torch.optim.AdamW(model.parameters(), lr=C.LR)
        fused = False

    # One fixed batch, repeated: throughput is unaffected, and a falling loss proves gradients flow.
    data = torch.randint(0, C.VOCAB, (C.BATCH, C.SEQ + 1), device=dev)
    x, y = data[:, :-1], data[:, 1:]
    use_autocast = args.dtype == "bf16"

    def step():
        with torch.autocast("mps", dtype=torch.bfloat16, enabled=use_autocast):
            logits = model(x)
        loss = F.cross_entropy(logits.float().view(-1, C.VOCAB), y.reshape(-1))
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        return loss

    losses, times, mem_peak = [], [], 0
    for i in range(C.WARMUP_STEPS + C.MEASURE_STEPS):
        torch.mps.synchronize()
        t0 = time.perf_counter()
        loss = step()
        torch.mps.synchronize()
        dt = time.perf_counter() - t0
        losses.append(loss.item())
        mem_peak = max(mem_peak, torch.mps.driver_allocated_memory())
        if i >= C.WARMUP_STEPS:
            times.append(dt)
        if not math.isfinite(losses[-1]):
            sys.exit(f"FAIL: non-finite loss {losses[-1]} at step {i}")

    C.emit(C.summarize(times, cfg, dict(
        framework="torch-mps",
        framework_version=torch.__version__,
        size=args.size,
        dtype=args.dtype + ("-autocast" if use_autocast else ""),
        adamw_fused=fused,
        peak_mem_gb=round(mem_peak / 2**30, 2),
        peak_mem_note="max of driver_allocated_memory sampled after each step",
        loss_first=round(losses[0], 4),
        loss_last=round(losses[-1], 4),
        loss_expected_at_init=round(math.log(C.VOCAB), 4),
        notes=notes,
    )))


if __name__ == "__main__":
    main()
