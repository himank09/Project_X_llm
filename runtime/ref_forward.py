"""NumPy fp32 reference forward pass for Contract W1 (chunk C7).

Matches bench/bench_mlx.py (D6 architecture: Llama-style decoder with RMSNorm,
half-split RoPE, causal attention, SwiGLU MLP, fused Wqkv, tied embeddings).
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Sequence

import numpy as np


def _infer_config(weights: Mapping[str, Any]) -> dict[str, Any]:
    """Return validated architecture config from weights['config'] or tensor shapes."""
    tok_emb = weights["tok_emb"]
    if tok_emb.ndim != 2:
        raise ValueError(f"tok_emb must be 2-D, got shape {tok_emb.shape}")
    vocab_size, dim = int(tok_emb.shape[0]), int(tok_emb.shape[1])

    if "config" in weights and weights["config"] is not None:
        raw = weights["config"]
        cfg = {
            "dim": int(raw["dim"]),
            "n_layers": int(raw["n_layers"]),
            "n_heads": int(raw["n_heads"]),
            "ffn_dim": int(raw["ffn_dim"]),
            "vocab_size": int(raw["vocab_size"]),
            "max_seq": int(raw["max_seq"]),
            "norm_eps": float(raw.get("norm_eps", 1e-5)),
            "rope_base": float(raw.get("rope_base", 10000.0)),
        }
        if cfg["vocab_size"] != vocab_size or cfg["dim"] != dim:
            raise ValueError(
                f"tok_emb shape {(vocab_size, dim)} does not match config "
                f"vocab_size={cfg['vocab_size']}, dim={cfg['dim']}"
            )
    else:
        n_layers = 0
        while f"layers.{n_layers}.wqkv" in weights:
            n_layers += 1
        if n_layers == 0:
            raise ValueError("No layers found in weights dict")
        ffn_dim = int(weights["layers.0.w1"].shape[0])
        if dim % 64 != 0:
            raise ValueError(
                f"Cannot infer n_heads for dim={dim}; provide weights['config']"
            )
        cfg = {
            "dim": dim,
            "n_layers": n_layers,
            "n_heads": dim // 64,
            "ffn_dim": ffn_dim,
            "vocab_size": vocab_size,
            "max_seq": 1024,
            "norm_eps": 1e-5,
            "rope_base": 10000.0,
        }

    if (
        cfg["dim"] <= 0
        or cfg["n_layers"] <= 0
        or cfg["n_heads"] <= 0
        or cfg["ffn_dim"] <= 0
        or cfg["vocab_size"] <= 0
        or cfg["max_seq"] <= 0
    ):
        raise ValueError(f"Invalid positive dimensions in config: {cfg}")
    if not (math.isfinite(cfg["norm_eps"]) and cfg["norm_eps"] > 0.0):
        raise ValueError(f"Invalid norm_eps: {cfg['norm_eps']}")
    if not (math.isfinite(cfg["rope_base"]) and cfg["rope_base"] > 0.0):
        raise ValueError(f"Invalid rope_base: {cfg['rope_base']}")
    if cfg["dim"] % cfg["n_heads"] != 0:
        raise ValueError(
            f"dim ({cfg['dim']}) must be divisible by n_heads ({cfg['n_heads']})"
        )
    head_dim = cfg["dim"] // cfg["n_heads"]
    if head_dim % 2 != 0:
        raise ValueError(f"head_dim ({head_dim}) must be even for RoPE")
    return cfg


def _rms_norm(x: np.ndarray, weight: np.ndarray, eps: float) -> np.ndarray:
    """RMSNorm over the last axis in float32."""
    x32 = np.asarray(x, dtype=np.float32)
    w32 = np.asarray(weight, dtype=np.float32)
    mean_sq = np.mean(x32 * x32, axis=-1, keepdims=True, dtype=np.float32)
    inv_rms = np.float32(1.0) / np.sqrt(mean_sq + np.float32(eps))
    return (x32 * inv_rms) * w32


def _rope_tables(seq_len: int, head_dim: int, base: float) -> tuple[np.ndarray, np.ndarray]:
    """Compute float32 cos/sin tables of shape [seq_len, head_dim // 2]."""
    half = head_dim // 2
    idx = np.arange(half, dtype=np.float64)
    inv_freq = 1.0 / (float(base) ** (2.0 * idx / float(head_dim)))
    positions = np.arange(seq_len, dtype=np.float64)
    angles = np.outer(positions, inv_freq)
    return np.cos(angles).astype(np.float32), np.sin(angles).astype(np.float32)


def _apply_rope_half_split(
    x: np.ndarray, cos: np.ndarray, sin: np.ndarray
) -> np.ndarray:
    """Apply half-split (non-interleaved) RoPE to x of shape [n_heads, T, head_dim]."""
    half = x.shape[-1] // 2
    x0 = x[:, :, :half]
    x1 = x[:, :, half:]
    c = cos[None, :, :]
    s = sin[None, :, :]
    out0 = x0 * c - x1 * s
    out1 = x0 * s + x1 * c
    return np.concatenate([out0, out1], axis=-1)


def _silu(x: np.ndarray) -> np.ndarray:
    """Overflow-safe float32 SiLU: x * sigmoid(x)."""
    x32 = np.asarray(x, dtype=np.float32)
    pos = x32 >= 0.0
    out = np.empty_like(x32, dtype=np.float32)
    if np.any(pos):
        xp = x32[pos]
        out[pos] = xp / (np.float32(1.0) + np.exp(-xp))
    if np.any(~pos):
        xn = x32[~pos]
        ex = np.exp(xn)
        out[~pos] = xn * (ex / (np.float32(1.0) + ex))
    return out


def forward(weights: Mapping[str, Any], ids: Sequence[int] | np.ndarray) -> np.ndarray:
    """Run full-sequence fp32 causal forward pass.

    Args:
        weights: Dict of fp32 numpy arrays matching Contract W1 tensor names.
        ids: 1-D sequence of integer token IDs of length T (1 <= T <= max_seq).

    Returns:
        float32 array of logits with shape [T, vocab_size].
    """
    cfg = _infer_config(weights)
    dim = cfg["dim"]
    n_layers = cfg["n_layers"]
    n_heads = cfg["n_heads"]
    head_dim = dim // n_heads
    vocab_size = cfg["vocab_size"]
    max_seq = cfg["max_seq"]
    eps = cfg["norm_eps"]
    rope_base = cfg["rope_base"]

    ids_raw = np.asarray(ids)
    if ids_raw.dtype == np.bool_ or not np.issubdtype(ids_raw.dtype, np.integer):
        raise TypeError(f"ids must be integer token IDs, got dtype {ids_raw.dtype}")
    ids_arr = ids_raw.astype(np.int64, copy=False)
    if ids_arr.ndim != 1:
        raise ValueError(f"ids must be 1-D, got shape {ids_arr.shape}")
    seq_len = int(ids_arr.shape[0])
    if seq_len < 1 or seq_len > max_seq:
        raise ValueError(f"Sequence length {seq_len} outside valid range [1, {max_seq}]")
    if int(ids_arr.min()) < 0 or int(ids_arr.max()) >= vocab_size:
        raise ValueError(
            f"Token IDs out of range [0, {vocab_size - 1}]: "
            f"min={int(ids_arr.min())}, max={int(ids_arr.max())}"
        )

    tok_emb = np.asarray(weights["tok_emb"], dtype=np.float32)
    x = tok_emb[ids_arr].copy()  # [T, D]

    cos, sin = _rope_tables(seq_len, head_dim, rope_base)
    scale = np.float32(1.0 / math.sqrt(head_dim))
    causal_mask = np.triu(
        np.full((seq_len, seq_len), -np.inf, dtype=np.float32), k=1
    )

    for layer_idx in range(n_layers):
        prefix = f"layers.{layer_idx}."
        attn_norm = np.asarray(weights[prefix + "attn_norm"], dtype=np.float32)
        wqkv = np.asarray(weights[prefix + "wqkv"], dtype=np.float32)
        wo = np.asarray(weights[prefix + "wo"], dtype=np.float32)
        mlp_norm = np.asarray(weights[prefix + "mlp_norm"], dtype=np.float32)
        w1 = np.asarray(weights[prefix + "w1"], dtype=np.float32)
        w3 = np.asarray(weights[prefix + "w3"], dtype=np.float32)
        w2 = np.asarray(weights[prefix + "w2"], dtype=np.float32)

        # Attention sub-block
        h = _rms_norm(x, attn_norm, eps)
        qkv = h @ wqkv.T  # [T, 3 * D]
        q, k, v = np.split(qkv, 3, axis=-1)
        q = q.reshape(seq_len, n_heads, head_dim).transpose(1, 0, 2)
        k = k.reshape(seq_len, n_heads, head_dim).transpose(1, 0, 2)
        v = v.reshape(seq_len, n_heads, head_dim).transpose(1, 0, 2)

        q = _apply_rope_half_split(q, cos, sin)
        k = _apply_rope_half_split(k, cos, sin)

        scores = np.matmul(q, np.swapaxes(k, -1, -2)) * scale  # [H, T, T]
        scores = scores + causal_mask[None, :, :]
        scores_max = np.max(scores, axis=-1, keepdims=True)
        exp_scores = np.exp(scores - scores_max)
        probs = exp_scores / np.sum(exp_scores, axis=-1, keepdims=True)

        att = np.matmul(probs, v)  # [H, T, hd]
        att = att.transpose(1, 0, 2).reshape(seq_len, dim)
        x = x + (att @ wo.T)

        # SwiGLU MLP sub-block
        h2 = _rms_norm(x, mlp_norm, eps)
        gate = _silu(h2 @ w1.T) * (h2 @ w3.T)
        x = x + (gate @ w2.T)

    final_norm = np.asarray(weights["final_norm"], dtype=np.float32)
    x = _rms_norm(x, final_norm, eps)
    logits = x @ tok_emb.T  # [T, V]
    return logits.astype(np.float32, copy=False)
