"""Weight file exporter (.xlm v1: f32, q8, and q4) and .vocab sidecar writer.

Implements Contracts W1, W2, and W3 (chunk C7):
- 256-byte zero-padded little-endian header (magic 'XLM1', version 1, optional vocab_sha256 at bytes 48..79)
- Hard S1-E architecture dimension bounds matching xlm.c
- 64-byte aligned tensor starts for direct mmap loading
- Symmetric per-group int8 (q8) and packed int4 (q4) quantization with scales first
- Random weight generator make_random(seed) for the fixed D6 architecture
- On-disk .xlm dequantizing loader load_xlm_as_f32() for reference parity checks
- Sidecar .vocab binary byte + BPE merge table (XLV1 v2, plus legacy v1) built from tokenizer/bpe.py
"""

from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
from typing import Any, Mapping

import numpy as np

# Allow importing tokenizer/bpe.py when invoked from repo root or runtime/
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from tokenizer.bpe import DEFAULT_PATTERN, Tokenizer  # noqa: E402

MAGIC_XLM = b"XLM1"
VERSION_XLM = 1
HEADER_SIZE = 256
ALIGN_BYTES = 64
WTYPE_F32 = 0
WTYPE_Q8 = 1
WTYPE_Q4 = 2

# S1-E header upper bounds
MAX_DIM = 8192
MAX_LAYERS = 128
MAX_HEADS = 256
MAX_FFN_DIM = 65536
MAX_VOCAB_SIZE = 262144
MAX_SEQ_LEN = 32768
MAX_GROUP_SIZE = 4096

MAGIC_VOCAB = b"XLV1"
VERSION_VOCAB_V1 = 1
VERSION_VOCAB = 2
MAX_VOCAB_POOL_BYTES = 64 * 1024 * 1024

DEFAULT_CONFIG: dict[str, Any] = {
    "dim": 768,
    "n_layers": 12,
    "n_heads": 12,
    "ffn_dim": 2048,
    "vocab_size": 32768,
    "max_seq": 1024,
    "norm_eps": 1e-5,
    "rope_base": 10000.0,
}

_HEADER_STRUCT = struct.Struct("<4s9I2f")
assert _HEADER_STRUCT.size == 48
_VOCAB_HASH_OFFSET = 48
_VOCAB_HASH_SIZE = 32
_HEX_CHARS = frozenset("0123456789abcdefABCDEF")


def _align_up(offset: int, align: int = ALIGN_BYTES) -> int:
    rem = offset % align
    return offset if rem == 0 else offset + (align - rem)


def sha256_file(path: str | Path) -> str:
    """Return lowercase 64-char hex SHA-256 of a file on disk."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _normalize_vocab_sha256(vocab_sha256: str | bytes | bytearray | None) -> bytes:
    """Convert optional vocab_sha256 (64-hex str or 32-byte bytes) into 32 header bytes."""
    if vocab_sha256 is None:
        return b"\x00" * _VOCAB_HASH_SIZE
    if isinstance(vocab_sha256, str):
        if len(vocab_sha256) != 64 or not all(c in _HEX_CHARS for c in vocab_sha256):
            raise ValueError(
                "vocab_sha256 string must be exactly 64 hexadecimal characters"
            )
        digest = bytes.fromhex(vocab_sha256)
    elif isinstance(vocab_sha256, (bytes, bytearray)):
        if len(vocab_sha256) != _VOCAB_HASH_SIZE:
            raise ValueError(
                f"vocab_sha256 bytes must have length 32, got {len(vocab_sha256)}"
            )
        digest = bytes(vocab_sha256)
    else:
        raise TypeError(
            f"vocab_sha256 must be str, bytes, or None, got {type(vocab_sha256).__name__}"
        )
    if digest == b"\x00" * _VOCAB_HASH_SIZE:
        raise ValueError(
            "vocab_sha256 cannot be 32 zero bytes (reserved sentinel for unrecorded hash)"
        )
    return digest


def make_random(
    seed: int, config: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """Build randomly initialized fp32 weights (std=0.02, norms=1.0)."""
    cfg = dict(DEFAULT_CONFIG)
    if config is not None:
        cfg.update(config)

    dim = int(cfg["dim"])
    n_layers = int(cfg["n_layers"])
    n_heads = int(cfg["n_heads"])
    ffn_dim = int(cfg["ffn_dim"])
    vocab_size = int(cfg["vocab_size"])
    max_seq = int(cfg["max_seq"])
    if (
        dim <= 0
        or n_layers <= 0
        or n_heads <= 0
        or ffn_dim <= 0
        or vocab_size <= 0
        or max_seq <= 0
    ):
        raise ValueError(f"All architecture dimensions must be positive: {cfg}")
    if dim % n_heads != 0 or (dim // n_heads) % 2 != 0:
        raise ValueError(f"Invalid dim={dim}, n_heads={n_heads} for RoPE")

    rng = np.random.default_rng(seed)

    def rand_mat(rows: int, cols: int) -> np.ndarray:
        return rng.normal(0.0, 0.02, size=(rows, cols)).astype(np.float32)

    weights: dict[str, Any] = {
        "config": {
            "dim": dim,
            "n_layers": n_layers,
            "n_heads": n_heads,
            "ffn_dim": ffn_dim,
            "vocab_size": vocab_size,
            "max_seq": max_seq,
            "norm_eps": float(cfg["norm_eps"]),
            "rope_base": float(cfg["rope_base"]),
        },
        "tok_emb": rand_mat(vocab_size, dim),
    }

    for i in range(n_layers):
        prefix = f"layers.{i}."
        weights[prefix + "attn_norm"] = np.ones(dim, dtype=np.float32)
        weights[prefix + "wqkv"] = rand_mat(3 * dim, dim)
        weights[prefix + "wo"] = rand_mat(dim, dim)
        weights[prefix + "mlp_norm"] = np.ones(dim, dtype=np.float32)
        weights[prefix + "w1"] = rand_mat(ffn_dim, dim)
        weights[prefix + "w3"] = rand_mat(ffn_dim, dim)
        weights[prefix + "w2"] = rand_mat(dim, ffn_dim)

    weights["final_norm"] = np.ones(dim, dtype=np.float32)
    return weights


def quantize_q8(
    weight: np.ndarray, group_size: int = 64
) -> tuple[np.ndarray, np.ndarray]:
    """Symmetric per-group int8 quantization along the last (in) dimension.

    Returns:
        scales: float32 array of shape [rows, cols // group_size]
        qvals: int8 array of shape [rows, cols]
    """
    arr = np.ascontiguousarray(weight, dtype=np.float32)
    if arr.ndim != 2:
        raise ValueError(f"quantize_q8 expects a 2-D matrix, got shape {arr.shape}")
    rows, cols = arr.shape
    if group_size <= 0 or group_size > MAX_GROUP_SIZE or cols % group_size != 0:
        raise ValueError(
            f"cols ({cols}) must be divisible by group_size in [1, {MAX_GROUP_SIZE}] (got {group_size})"
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("Cannot quantize matrix containing NaN or Inf")

    n_groups = cols // group_size
    grouped = arr.reshape(rows, n_groups, group_size)
    max_abs = np.max(np.abs(grouped), axis=-1)  # [rows, n_groups], f32
    scales = (max_abs / np.float32(127.0)).astype(np.float32)

    qvals = np.zeros_like(grouped, dtype=np.int8)
    nonzero = scales > np.float32(0.0)
    if np.any(nonzero):
        scaled = grouped[nonzero] / scales[nonzero, None]
        qvals[nonzero] = np.clip(np.rint(scaled), -127.0, 127.0).astype(np.int8)

    return np.ascontiguousarray(scales, dtype="<f4"), np.ascontiguousarray(
        qvals.reshape(rows, cols), dtype="<i1"
    )


def quantize_q4(
    weight: np.ndarray, group_size: int = 64
) -> tuple[np.ndarray, np.ndarray]:
    """Symmetric per-group int4 quantization along the last (in) dimension.

    Stores biased 4-bit codes (q + 8 in 1..15; code 0 / -8 never appears),
    2 weights per byte with the low nibble holding the even column and the
    high nibble holding the odd column.

    Returns:
        scales: float32 array of shape [rows, cols // group_size]
        packed: uint8 array of shape [rows, cols // 2]
    """
    arr = np.ascontiguousarray(weight, dtype=np.float32)
    if arr.ndim != 2:
        raise ValueError(f"quantize_q4 expects a 2-D matrix, got shape {arr.shape}")
    rows, cols = arr.shape
    if (
        not isinstance(group_size, int)
        or isinstance(group_size, bool)
        or group_size < 2
        or group_size > MAX_GROUP_SIZE
        or (group_size % 2) != 0
        or (cols % group_size) != 0
    ):
        raise ValueError(
            f"q4 requires even group_size in [2, {MAX_GROUP_SIZE}] dividing cols ({cols}), "
            f"got {group_size}"
        )
    if not np.all(np.isfinite(arr)):
        raise ValueError("Cannot quantize matrix containing NaN or Inf")

    n_groups = cols // group_size
    grouped = arr.reshape(rows, n_groups, group_size)
    max_abs = np.max(np.abs(grouped), axis=-1)  # [rows, n_groups], f32
    scales = (max_abs / np.float32(7.0)).astype(np.float32)

    qvals = np.zeros_like(grouped, dtype=np.int8)
    nonzero = scales > np.float32(0.0)
    if np.any(nonzero):
        scaled = grouped[nonzero] / scales[nonzero, None]
        qvals[nonzero] = np.clip(np.rint(scaled), -7.0, 7.0).astype(np.int8)

    codes = (qvals.reshape(rows, cols).astype(np.int16) + 8).astype(np.uint8)
    packed = (codes[:, 0::2] | (codes[:, 1::2] << np.uint8(4))).astype(np.uint8)
    return np.ascontiguousarray(scales, dtype="<f4"), np.ascontiguousarray(
        packed, dtype="u1"
    )


def dequantize_q4(
    scales: np.ndarray, packed: np.ndarray, group_size: int
) -> np.ndarray:
    """Dequantize packed q4 matrix back to float32, rejecting forbidden code 0 (-8)."""
    sc = np.asarray(scales, dtype=np.float32)
    pk = np.asarray(packed, dtype=np.uint8)
    if pk.ndim != 2 or sc.ndim != 2:
        raise ValueError(
            f"dequantize_q4 expects 2-D scales and packed arrays, got {sc.shape} and {pk.shape}"
        )
    rows, packed_cols = pk.shape
    cols = packed_cols * 2
    if (
        not isinstance(group_size, int)
        or isinstance(group_size, bool)
        or group_size < 2
        or group_size > MAX_GROUP_SIZE
        or (group_size % 2) != 0
        or (cols % group_size) != 0
    ):
        raise ValueError(
            f"Invalid q4 group_size {group_size} for cols={cols}"
        )
    n_groups = cols // group_size
    if sc.shape != (rows, n_groups):
        raise ValueError(
            f"scales shape {sc.shape} != expected {(rows, n_groups)}"
        )

    lo = pk & np.uint8(0x0F)
    hi = (pk >> np.uint8(4)) & np.uint8(0x0F)
    if np.any(lo == 0) or np.any(hi == 0):
        raise ValueError("Invalid q4 payload: forbidden code 0 (-8) encountered")

    q = np.empty((rows, cols), dtype=np.float32)
    q[:, 0::2] = (lo.astype(np.int16) - 8).astype(np.float32)
    q[:, 1::2] = (hi.astype(np.int16) - 8).astype(np.float32)
    out = (q.reshape(rows, n_groups, group_size) * sc[:, :, None]).reshape(rows, cols)
    return np.ascontiguousarray(out, dtype=np.float32)


def load_xlm_as_f32(path: str | Path) -> dict[str, Any]:
    """Read an .xlm (f32, q8, or q4) file from disk and dequantize all tensors to fp32."""
    data = Path(path).read_bytes()
    if len(data) < HEADER_SIZE:
        raise ValueError(f"Truncated .xlm header ({len(data)} < {HEADER_SIZE})")

    (
        magic,
        version,
        wtype,
        dim,
        n_layers,
        n_heads,
        ffn_dim,
        vocab_size,
        max_seq,
        group_size,
        norm_eps,
        rope_base,
    ) = _HEADER_STRUCT.unpack_from(data, 0)
    if magic != MAGIC_XLM:
        raise ValueError(f"Invalid magic {magic!r}")
    if version != VERSION_XLM:
        raise ValueError(f"Unsupported version {version}")
    if any(data[_VOCAB_HASH_OFFSET + _VOCAB_HASH_SIZE : HEADER_SIZE]):
        raise ValueError("Non-zero reserved header bytes")
    if wtype not in (WTYPE_F32, WTYPE_Q8, WTYPE_Q4):
        raise ValueError(f"Unknown weight_type {wtype}")

    cfg = _resolve_config(
        {},
        {
            "dim": dim,
            "n_layers": n_layers,
            "n_heads": n_heads,
            "ffn_dim": ffn_dim,
            "vocab_size": vocab_size,
            "max_seq": max_seq,
            "norm_eps": norm_eps,
            "rope_base": rope_base,
        },
    )
    if wtype == WTYPE_F32:
        if group_size != 0:
            raise ValueError(f"f32 requires group_size=0, got {group_size}")
    elif wtype == WTYPE_Q8:
        if not (1 <= group_size <= MAX_GROUP_SIZE) or (dim % group_size) != 0 or (ffn_dim % group_size) != 0:
            raise ValueError(f"Invalid q8 group_size {group_size}")
    else:
        if (
            not (2 <= group_size <= MAX_GROUP_SIZE)
            or (group_size % 2) != 0
            or (dim % group_size) != 0
            or (ffn_dim % group_size) != 0
        ):
            raise ValueError(f"Invalid q4 group_size {group_size}")

    weights: dict[str, Any] = {"config": cfg}
    offset = HEADER_SIZE
    for key, shape, is_matrix in _tensor_specs(cfg):
        offset = _align_up(offset, ALIGN_BYTES)
        if wtype == WTYPE_F32 or not is_matrix:
            n_elems = int(np.prod(shape))
            nbytes = n_elems * 4
            if offset + nbytes > len(data):
                raise ValueError(f"Truncated tensor {key!r}")
            arr = np.frombuffer(data, dtype="<f4", count=n_elems, offset=offset).reshape(shape).copy()
            weights[key] = arr.astype(np.float32, copy=False)
            offset += nbytes
        elif wtype == WTYPE_Q8:
            rows, cols = shape
            n_groups = cols // group_size
            sc_bytes = rows * n_groups * 4
            q_bytes = rows * cols
            if offset + sc_bytes + q_bytes > len(data):
                raise ValueError(f"Truncated q8 tensor {key!r}")
            scales = np.frombuffer(data, dtype="<f4", count=rows * n_groups, offset=offset).reshape(rows, n_groups)
            offset += sc_bytes
            qvals = np.frombuffer(data, dtype="<i1", count=rows * cols, offset=offset).reshape(rows, cols)
            offset += q_bytes
            deq = (
                qvals.reshape(rows, n_groups, group_size).astype(np.float32)
                * scales.astype(np.float32)[:, :, None]
            ).reshape(rows, cols)
            weights[key] = np.ascontiguousarray(deq, dtype=np.float32)
        else:
            rows, cols = shape
            n_groups = cols // group_size
            sc_bytes = rows * n_groups * 4
            pk_bytes = rows * (cols // 2)
            if offset + sc_bytes + pk_bytes > len(data):
                raise ValueError(f"Truncated q4 tensor {key!r}")
            scales = np.frombuffer(data, dtype="<f4", count=rows * n_groups, offset=offset).reshape(rows, n_groups)
            offset += sc_bytes
            packed = np.frombuffer(data, dtype="u1", count=pk_bytes, offset=offset).reshape(rows, cols // 2)
            offset += pk_bytes
            weights[key] = dequantize_q4(scales, packed, group_size)

    if offset != len(data):
        raise ValueError(f"File size mismatch: expected {offset}, got {len(data)}")
    return weights


def _tensor_specs(cfg: Mapping[str, Any]) -> list[tuple[str, tuple[int, ...], bool]]:
    """Return ordered list of (key, expected_shape, is_quantizable_matrix)."""
    dim = int(cfg["dim"])
    n_layers = int(cfg["n_layers"])
    ffn_dim = int(cfg["ffn_dim"])
    vocab_size = int(cfg["vocab_size"])

    specs: list[tuple[str, tuple[int, ...], bool]] = [
        ("tok_emb", (vocab_size, dim), True),
    ]
    for i in range(n_layers):
        p = f"layers.{i}."
        specs.extend(
            [
                (p + "attn_norm", (dim,), False),
                (p + "wqkv", (3 * dim, dim), True),
                (p + "wo", (dim, dim), True),
                (p + "mlp_norm", (dim,), False),
                (p + "w1", (ffn_dim, dim), True),
                (p + "w3", (ffn_dim, dim), True),
                (p + "w2", (dim, ffn_dim), True),
            ]
        )
    specs.append(("final_norm", (dim,), False))
    return specs


def _resolve_config(
    weights: Mapping[str, Any], config: Mapping[str, Any] | None
) -> dict[str, Any]:
    if config is not None:
        raw = dict(config)
    elif "config" in weights and weights["config"] is not None:
        raw = dict(weights["config"])
    else:
        if "tok_emb" not in weights:
            raise KeyError("Missing 'tok_emb' tensor to infer config")
        tok_emb = np.asarray(weights["tok_emb"])
        if tok_emb.ndim != 2:
            raise ValueError(f"tok_emb must be 2-D, got shape {tok_emb.shape}")
        vocab_size, dim = int(tok_emb.shape[0]), int(tok_emb.shape[1])
        n_layers = 0
        while f"layers.{n_layers}.wqkv" in weights:
            n_layers += 1
        if n_layers == 0:
            raise ValueError("No layers found in weights dict")
        ffn_dim = int(np.asarray(weights["layers.0.w1"]).shape[0])
        if dim % 64 != 0:
            raise ValueError(
                f"Cannot infer n_heads for dim={dim}; provide config explicitly"
            )
        raw = {
            "dim": dim,
            "n_layers": n_layers,
            "n_heads": dim // 64,
            "ffn_dim": ffn_dim,
            "vocab_size": vocab_size,
            "max_seq": DEFAULT_CONFIG["max_seq"],
            "norm_eps": DEFAULT_CONFIG["norm_eps"],
            "rope_base": DEFAULT_CONFIG["rope_base"],
        }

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
    if not (1 <= cfg["dim"] <= MAX_DIM):
        raise ValueError(f"dim must be in [1, {MAX_DIM}], got {cfg['dim']}")
    if not (1 <= cfg["n_layers"] <= MAX_LAYERS):
        raise ValueError(f"n_layers must be in [1, {MAX_LAYERS}], got {cfg['n_layers']}")
    if not (1 <= cfg["n_heads"] <= MAX_HEADS):
        raise ValueError(f"n_heads must be in [1, {MAX_HEADS}], got {cfg['n_heads']}")
    if not (1 <= cfg["ffn_dim"] <= MAX_FFN_DIM):
        raise ValueError(f"ffn_dim must be in [1, {MAX_FFN_DIM}], got {cfg['ffn_dim']}")
    if not (1 <= cfg["vocab_size"] <= MAX_VOCAB_SIZE):
        raise ValueError(
            f"vocab_size must be in [1, {MAX_VOCAB_SIZE}], got {cfg['vocab_size']}"
        )
    if not (1 <= cfg["max_seq"] <= MAX_SEQ_LEN):
        raise ValueError(f"max_seq must be in [1, {MAX_SEQ_LEN}], got {cfg['max_seq']}")
    if cfg["dim"] % cfg["n_heads"] != 0 or (cfg["dim"] // cfg["n_heads"]) % 2 != 0:
        raise ValueError(f"dim={cfg['dim']} incompatible with n_heads={cfg['n_heads']}")
    norm_eps_32 = float(np.float32(cfg["norm_eps"]))
    rope_base_32 = float(np.float32(cfg["rope_base"]))
    if not (np.isfinite(norm_eps_32) and norm_eps_32 > 0.0):
        raise ValueError(f"Invalid norm_eps: {cfg['norm_eps']}")
    if not (np.isfinite(rope_base_32) and rope_base_32 > 0.0):
        raise ValueError(f"Invalid rope_base: {cfg['rope_base']}")
    return cfg


_QUANT_UNSET: Any = object()


def export_xlm(
    weights: Mapping[str, Any],
    path: str | Path,
    quant: Any = _QUANT_UNSET,
    group_size: int = 64,
    config: Mapping[str, Any] | None = None,
    *,
    vocab_sha256: str | bytes | bytearray | None = None,
    weight_type: str | None = None,
) -> Path:
    """Export weights dict to a Contract W1/W2/W3 .xlm file (f32, q8, or q4)."""
    if weight_type is not None:
        if quant is not _QUANT_UNSET and quant != weight_type:
            raise ValueError(
                f"Conflicting quant={quant!r} and weight_type={weight_type!r}"
            )
        mode = weight_type
    elif quant is _QUANT_UNSET:
        mode = "f32"
    else:
        mode = quant

    if mode not in ("f32", "q8", "q4"):
        raise ValueError(
            f"Unsupported weight type {mode!r}; expected 'f32', 'q8', or 'q4'"
        )

    vocab_digest = _normalize_vocab_sha256(vocab_sha256)
    cfg = _resolve_config(weights, config)
    if mode == "f32":
        wtype = WTYPE_F32
        hdr_group_size = 0
    elif mode == "q8":
        wtype = WTYPE_Q8
        if not isinstance(group_size, int) or isinstance(group_size, bool) or not (1 <= group_size <= MAX_GROUP_SIZE):
            raise ValueError(
                f"group_size must be in [1, {MAX_GROUP_SIZE}] for q8, got {group_size}"
            )
        if cfg["dim"] % group_size != 0 or cfg["ffn_dim"] % group_size != 0:
            raise ValueError(
                f"dim ({cfg['dim']}) and ffn_dim ({cfg['ffn_dim']}) must be "
                f"divisible by group_size ({group_size})"
            )
        hdr_group_size = int(group_size)
    else:
        wtype = WTYPE_Q4
        if (
            not isinstance(group_size, int)
            or isinstance(group_size, bool)
            or not (2 <= group_size <= MAX_GROUP_SIZE)
            or (group_size % 2) != 0
        ):
            raise ValueError(
                f"group_size must be an even integer in [2, {MAX_GROUP_SIZE}] for q4, "
                f"got {group_size}"
            )
        if cfg["dim"] % group_size != 0 or cfg["ffn_dim"] % group_size != 0:
            raise ValueError(
                f"dim ({cfg['dim']}) and ffn_dim ({cfg['ffn_dim']}) must be "
                f"divisible by group_size ({group_size})"
            )
        hdr_group_size = int(group_size)

    specs = _tensor_specs(cfg)
    for key, expected_shape, _ in specs:
        if key not in weights:
            raise KeyError(f"Missing required weight tensor: {key!r}")
        arr = np.asarray(weights[key])
        if arr.shape != expected_shape:
            raise ValueError(
                f"Tensor {key!r} shape {arr.shape} != expected {expected_shape}"
            )
        arr32 = np.asarray(arr, dtype="<f4")
        if not np.all(np.isfinite(arr32)):
            raise ValueError(
                f"Tensor {key!r} contains non-finite values after float32 conversion"
            )

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    prefix_hdr = _HEADER_STRUCT.pack(
        MAGIC_XLM,
        VERSION_XLM,
        wtype,
        cfg["dim"],
        cfg["n_layers"],
        cfg["n_heads"],
        cfg["ffn_dim"],
        cfg["vocab_size"],
        cfg["max_seq"],
        hdr_group_size,
        cfg["norm_eps"],
        cfg["rope_base"],
    )
    assert len(prefix_hdr) == _VOCAB_HASH_OFFSET
    reserved_len = HEADER_SIZE - _VOCAB_HASH_OFFSET - _VOCAB_HASH_SIZE
    header = prefix_hdr + vocab_digest + (b"\x00" * reserved_len)
    assert len(header) == HEADER_SIZE

    fd, tmp_name = tempfile.mkstemp(
        prefix=".tmp_xlm_", suffix=".xlm", dir=str(out_path.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(header)
            offset = HEADER_SIZE

            for key, _, is_matrix in specs:
                aligned = _align_up(offset, ALIGN_BYTES)
                if aligned > offset:
                    f.write(b"\x00" * (aligned - offset))
                    offset = aligned

                arr = np.ascontiguousarray(weights[key], dtype="<f4")
                if wtype == WTYPE_Q8 and is_matrix:
                    scales, qvals = quantize_q8(arr, group_size=hdr_group_size)
                    scales_bytes = scales.tobytes(order="C")
                    qvals_bytes = qvals.tobytes(order="C")
                    f.write(scales_bytes)
                    f.write(qvals_bytes)
                    offset += len(scales_bytes) + len(qvals_bytes)
                elif wtype == WTYPE_Q4 and is_matrix:
                    scales, packed = quantize_q4(arr, group_size=hdr_group_size)
                    scales_bytes = scales.tobytes(order="C")
                    packed_bytes = packed.tobytes(order="C")
                    f.write(scales_bytes)
                    f.write(packed_bytes)
                    offset += len(scales_bytes) + len(packed_bytes)
                else:
                    raw = arr.tobytes(order="C")
                    f.write(raw)
                    offset += len(raw)

        os.replace(tmp_path, out_path)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    return out_path


def sidecar_vocab_path(xlm_path: str | Path) -> Path:
    """Return conventional .vocab sidecar path for a given .xlm model path."""
    p = Path(xlm_path)
    if p.suffix == ".xlm":
        return p.with_suffix(".vocab")
    return Path(str(p) + ".vocab")


def export_vocab(
    tokenizer: Tokenizer | str | Path,
    path: str | Path,
    *,
    version: int = VERSION_VOCAB,
) -> Path:
    """Write a .vocab binary byte (+ BPE merge in v2) table from a Tokenizer or JSON file."""
    if version not in (VERSION_VOCAB_V1, VERSION_VOCAB):
        raise ValueError(f"Unsupported .vocab version {version}; expected 1 or 2")

    if isinstance(tokenizer, (str, Path)):
        tok = Tokenizer.load(str(tokenizer))
    elif isinstance(tokenizer, Tokenizer):
        tok = tokenizer
    else:
        raise TypeError(
            f"tokenizer must be a Tokenizer instance or JSON path, got {type(tokenizer).__name__}"
        )

    if version == VERSION_VOCAB and tok._pattern_str != DEFAULT_PATTERN:
        raise ValueError(
            "Extended .vocab v2 requires tokenizer pattern equal to DEFAULT_PATTERN"
        )

    id_to_bytes = tok._id_to_bytes
    vocab_size = tok.vocab_size
    if len(id_to_bytes) != vocab_size:
        raise ValueError(
            f"Tokenizer byte table length {len(id_to_bytes)} != vocab_size {vocab_size}"
        )
    if not (1 <= vocab_size <= MAX_VOCAB_SIZE):
        raise ValueError(
            f"Tokenizer vocab_size {vocab_size} outside [1, {MAX_VOCAB_SIZE}]"
        )

    offsets = np.empty(vocab_size + 1, dtype="<u4")
    pos = 0
    for idx, raw in enumerate(id_to_bytes):
        offsets[idx] = pos
        pos += len(raw)
        if pos > MAX_VOCAB_POOL_BYTES:
            raise ValueError(
                f"Vocabulary byte pool ({pos} B) exceeds {MAX_VOCAB_POOL_BYTES}-byte limit"
            )
    offsets[vocab_size] = pos
    pool = b"".join(id_to_bytes)
    assert len(pool) == pos

    merges_bytes = b""
    if version == VERSION_VOCAB:
        n_merges = len(tok._merges)
        if n_merges > 0:
            merges_arr = np.asarray(tok._merges, dtype="<u4")
            assert merges_arr.shape == (n_merges, 2)
            merges_bytes = merges_arr.tobytes(order="C")
        header = struct.pack("<4s4I", MAGIC_VOCAB, VERSION_VOCAB, vocab_size, pos, n_merges)
    else:
        header = struct.pack("<4s3I", MAGIC_VOCAB, VERSION_VOCAB_V1, vocab_size, pos)

    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        prefix=".tmp_xlv_", suffix=".vocab", dir=str(out_path.parent)
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(header)
            f.write(offsets.tobytes(order="C"))
            f.write(pool)
            if merges_bytes:
                f.write(merges_bytes)
        os.replace(tmp_path, out_path)
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    return out_path


def make_synthetic_tokenizer(vocab_size: int) -> Tokenizer:
    """Build a valid tokenizer.bpe.Tokenizer of exact size vocab_size for testing/demos.

    Uses ASCII lowercase/space merges so decoded random tokens produce readable bytes.
    For vocab_size < 256 + len(SPECIAL_TOKENS), uses raw bytes + trimmed specials.
    """
    specials = list(Tokenizer.SPECIAL_TOKENS)
    min_with_specials = 256 + len(specials)
    if vocab_size < 256:
        raise ValueError(
            f"make_synthetic_tokenizer requires vocab_size >= 256, got {vocab_size}"
        )
    if vocab_size < min_with_specials:
        return Tokenizer(merges=[], special_tokens=specials[: vocab_size - 256])

    n_merges = vocab_size - min_with_specials
    merges: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    alphabet = list(b" etaoinshrdlcumwfgypbvkjxqz")
    for a in alphabet:
        for b in alphabet:
            if len(merges) >= n_merges:
                break
            pair = (a, b)
            if pair not in seen:
                seen.add(pair)
                merges.append(pair)
        if len(merges) >= n_merges:
            break

    cur_base = 256
    while len(merges) < n_merges:
        for b in alphabet:
            if len(merges) >= n_merges:
                break
            pair = (cur_base, b)
            if pair not in seen:
                seen.add(pair)
                merges.append(pair)
        cur_base += 1

    tok = Tokenizer(merges=merges, special_tokens=specials)
    assert tok.vocab_size == vocab_size
    return tok


def main() -> None:
    ap = argparse.ArgumentParser(
        description="Export random or saved weights to .xlm (+ optional .vocab sidecar)."
    )
    ap.add_argument("output", help="Output .xlm file path")
    ap.add_argument("--seed", type=int, default=0, help="Random seed for make_random")
    ap.add_argument(
        "--quant",
        "--weight-type",
        dest="quant",
        choices=["f32", "q8", "q4"],
        default="f32",
    )
    ap.add_argument("--group-size", type=int, default=64)
    ap.add_argument("--tokenizer", type=str, default=None, help="Path to saved tokenizer JSON")
    ap.add_argument(
        "--write-vocab",
        action="store_true",
        help="Write a .vocab sidecar and record its SHA-256 in the .xlm header",
    )
    args = ap.parse_args()

    tok: Tokenizer | None = None
    cfg: dict[str, Any] | None = None
    if args.tokenizer is not None:
        tok = Tokenizer.load(args.tokenizer)
        cfg = {"vocab_size": tok.vocab_size}

    weights = make_random(args.seed, config=cfg)
    out_target = Path(args.output)
    v_hash: str | None = None
    vpath: Path | None = None
    if tok is not None or args.write_vocab:
        vpath = sidecar_vocab_path(out_target)
        if tok is None:
            tok = make_synthetic_tokenizer(weights["config"]["vocab_size"])
        export_vocab(tok, vpath)
        v_hash = sha256_file(vpath)

    out = export_xlm(
        weights,
        out_target,
        quant=args.quant,
        group_size=args.group_size,
        vocab_sha256=v_hash,
    )
    print(f"Wrote {out} ({out.stat().st_size:,} bytes, quant={args.quant})")
    if vpath is not None and tok is not None:
        print(
            f"Wrote {vpath} ({vpath.stat().st_size:,} bytes, vocab={tok.vocab_size}, sha256={v_hash})"
        )


if __name__ == "__main__":
    main()
