"""The production model (chunk C5): a Llama-style decoder in MLX.

Architecture matches Contract W1 and bench/bench_mlx.py exactly:
RMSNorm (learned weight, no bias), half-split RoPE, causal attention,
SwiGLU MLP, tied embeddings, no biases anywhere.

Parameter names mirror W1 tensor names (tok_emb, layers.{i}.wqkv, ...), so
exporting to the C runtime is a straight rename (see model/weights.py).

Precision (D5): weights stay fp32; `compute_dtype=mx.bfloat16` runs the math in
bf16 (mixed precision). `compute_dtype=mx.float32` runs everything in fp32.
"""

import math

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim

from .config import ModelConfig


class Linear(nn.Module):
    """Bias-free linear layer, weight [out, in], computing in the input's dtype."""

    def __init__(self, in_dim: int, out_dim: int, std: float):
        super().__init__()
        self.weight = mx.random.normal((out_dim, in_dim)) * std

    def __call__(self, x):
        return x @ self.weight.astype(x.dtype).T


class RMSNorm(nn.Module):
    def __init__(self, dim: int, eps: float):
        super().__init__()
        self.weight = mx.ones((dim,))
        self.eps = eps

    def __call__(self, x):
        return mx.fast.rms_norm(x, self.weight.astype(x.dtype), self.eps)


class Block(nn.Module):
    def __init__(self, cfg: ModelConfig, std: float, resid_std: float):
        super().__init__()
        self.n_heads = cfg.n_heads
        self.attn_norm = RMSNorm(cfg.dim, cfg.norm_eps)
        self.wqkv = Linear(cfg.dim, 3 * cfg.dim, std)  # q rows, then k rows, then v rows (W1)
        self.wo = Linear(cfg.dim, cfg.dim, resid_std)
        self.mlp_norm = RMSNorm(cfg.dim, cfg.norm_eps)
        self.w1 = Linear(cfg.dim, cfg.ffn_dim, std)
        self.w3 = Linear(cfg.dim, cfg.ffn_dim, std)
        self.w2 = Linear(cfg.ffn_dim, cfg.dim, resid_std)
        self.rope = nn.RoPE(cfg.head_dim, traditional=False, base=cfg.rope_base)

    def __call__(self, x):
        B, T, D = x.shape
        hd = D // self.n_heads
        q, k, v = mx.split(self.wqkv(self.attn_norm(x)), 3, axis=-1)
        q, k, v = (t.reshape(B, T, self.n_heads, hd).transpose(0, 2, 1, 3) for t in (q, k, v))
        q, k = self.rope(q), self.rope(k)
        att = mx.fast.scaled_dot_product_attention(q, k, v, scale=hd**-0.5, mask="causal")
        x = x + self.wo(att.transpose(0, 2, 1, 3).reshape(B, T, D))
        h = self.mlp_norm(x)
        return x + self.w2(nn.silu(self.w1(h)) * self.w3(h))


class GPT(nn.Module):
    """Init: N(0, 0.02) for embeddings and matrices. The residual output projections
    (wo, w2) use N(0, 0.02 / sqrt(2 * n_layers)), the GPT-2 scheme that keeps the
    residual stream's variance from growing with depth. Norm weights start at 1."""

    def __init__(self, cfg: ModelConfig, compute_dtype=mx.float32, seed: int = 0):
        super().__init__()
        mx.random.seed(seed)
        self.cfg = cfg
        self.compute_dtype = compute_dtype
        std, resid_std = 0.02, 0.02 / math.sqrt(2 * cfg.n_layers)
        self.tok_emb = nn.Embedding(cfg.vocab_size, cfg.dim)
        self.tok_emb.weight = mx.random.normal((cfg.vocab_size, cfg.dim)) * std
        self.layers = [Block(cfg, std, resid_std) for _ in range(cfg.n_layers)]
        self.final_norm = RMSNorm(cfg.dim, cfg.norm_eps)

    def __call__(self, ids):
        if ids.shape[-1] > self.cfg.max_seq:
            raise ValueError(f"sequence length {ids.shape[-1]} exceeds max_seq {self.cfg.max_seq}")
        x = self.tok_emb(ids).astype(self.compute_dtype)
        for layer in self.layers:
            x = layer(x)
        x = self.final_norm(x)
        return x @ self.tok_emb.weight.astype(x.dtype).T  # tied output head


def loss_fn(model: GPT, x, y):
    """Mean next-token cross-entropy, computed in fp32."""
    logits = model(x).astype(mx.float32)
    return nn.losses.cross_entropy(logits, y, reduction="mean")


def make_optimizer(lr, weight_decay: float = 0.1):
    """AdamW with bias correction ON (MLX defaults it to OFF, which makes early
    updates 3-6x too large: Stage 0 finding, D5).

    Weight decay applies only to matrices (ndim >= 2: embedding and projections),
    never to RMSNorm weights, which decay would pull toward zero."""
    def adamw(wd):
        return optim.AdamW(learning_rate=lr, betas=[0.9, 0.95], eps=1e-8,
                           weight_decay=wd, bias_correction=True)
    return optim.MultiOptimizer([adamw(weight_decay), adamw(0.0)],
                                filters=[lambda path, w: w.ndim >= 2])
