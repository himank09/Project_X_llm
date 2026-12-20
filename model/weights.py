"""Convert between the MLX model and Contract W1 weight dicts (runtime/export.py)."""

import mlx.core as mx
import numpy as np
from mlx.utils import tree_flatten

from .config import ModelConfig
from .model import GPT


def w1_name(mlx_name: str) -> str:
    """'tok_emb.weight' -> 'tok_emb'; 'layers.3.wqkv.weight' -> 'layers.3.wqkv'."""
    if not mlx_name.endswith(".weight"):
        raise ValueError(f"unexpected parameter name {mlx_name!r}")
    return mlx_name[: -len(".weight")]


def to_w1_dict(model: GPT) -> dict:
    """fp32 numpy weights keyed by W1 tensor names, plus the 'config' entry."""
    out = {"config": model.cfg.to_w1()}
    for name, arr in tree_flatten(model.parameters()):
        out[w1_name(name)] = np.array(arr.astype(mx.float32))
    expected = 1 + 1 + 7 * model.cfg.n_layers + 1  # config, tok_emb, per-layer tensors, final_norm
    if len(out) != expected:
        raise ValueError(f"expected {expected} entries, got {len(out)}: {sorted(out)}")
    return out


def from_w1_dict(weights: dict, cfg: ModelConfig, compute_dtype=mx.float32) -> GPT:
    """Build an MLX model from a W1 weight dict. Shapes are checked strictly."""
    model = GPT(cfg, compute_dtype=compute_dtype)
    pairs = []
    for name, arr in tree_flatten(model.parameters()):
        src = weights[w1_name(name)]
        if tuple(src.shape) != tuple(arr.shape):
            raise ValueError(f"{name}: shape {src.shape} != model {arr.shape}")
        pairs.append((name, mx.array(np.asarray(src, dtype=np.float32))))
    model.load_weights(pairs, strict=True)
    return model
