"""Deterministic ASan/UBSan mutation fuzzer for Contracts W2 (S1-F), W3 (q4), W4 (chat/stop-eos), and W6 (calc).

Feeds corrupted .xlm (f32, q8, q4) files, corrupted .vocab (v1 & v2) files,
hostile UTF-8 / binary --text / --text-file / --encode-batch / --chat / --chat-ids-only / --stop-eos /
--calc-eval / --calc-eval-batch / --calc-tool-only / --calc inputs, and malformed / out-of-bounds CLI
arguments to runtime/xlm_asan.

Pass criteria:
  - 0 crashes (signals / exit code < 0 or >= 128)
  - 0 AddressSanitizer / UndefinedBehaviorSanitizer reports
  - 0 timeouts
  - 0 validation bypasses (every `must_reject` violation exits non-zero)

Usage:
    .venv/bin/python -m runtime.fuzz --file-cases 500 --cli-cases 200 --q4-cases 300 --chat-cases 300 --calc-eval-cases 20000 --calc-gen-cases 2000 --workers 8
    .venv/bin/python -m runtime.fuzz --file-cases 500 --cli-cases 200 --q4-cases 500 --chat-cases 10000 --workers 8
    .venv/bin/python -m runtime.fuzz --cases 100000 --workers 8 --checkpoint /tmp/xlm_fuzz.ckpt.jsonl
    .venv/bin/python -m runtime.fuzz --replay <case_id>
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import hashlib
import json
import math
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
import time
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from runtime.export import (  # noqa: E402
    ALIGN_BYTES,
    HEADER_SIZE,
    MAX_DIM,
    MAX_FFN_DIM,
    MAX_GROUP_SIZE,
    MAX_HEADS,
    MAX_LAYERS,
    MAX_SEQ_LEN,
    MAX_VOCAB_SIZE,
    _align_up,
    _tensor_specs,
    export_vocab,
    export_xlm,
    make_random,
    sha256_file,
)
from tokenizer.bpe import Tokenizer  # noqa: E402

SANITIZER_MARKERS = (
    b"AddressSanitizer",
    b"UndefinedBehaviorSanitizer",
    b"runtime error:",
    b"SUMMARY: ",
    b"ERROR: LeakSanitizer",
)


def _sha256_bytes(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _q4_tensor_spans(cfg: dict[str, Any], group_size: int) -> list[dict[str, int]]:
    """Return exact byte spans of scales and packed nibbles for every q4 matrix."""
    spans: list[dict[str, int]] = []
    offset = HEADER_SIZE
    for _, shape, is_matrix in _tensor_specs(cfg):
        offset = _align_up(offset, ALIGN_BYTES)
        if not is_matrix:
            offset += int(shape[0]) * 4
        else:
            rows, cols = int(shape[0]), int(shape[1])
            sc_len = rows * (cols // group_size) * 4
            pk_len = rows * (cols // 2)
            spans.append(
                {
                    "scale_start": offset,
                    "scale_end": offset + sc_len,
                    "packed_start": offset + sc_len,
                    "packed_end": offset + sc_len + pk_len,
                }
            )
            offset += sc_len + pk_len
    return spans


def _build_seed_corpus(seed_dir: Path) -> dict[str, Any]:
    """Build compact valid f32/q8/q4 .xlm and v1/v2 .vocab base artifacts."""
    docs = [
        "Hello world! The quick brown fox jumps over 12345.\n",
        "café हिन्दी 日本語 🚀 def f(x): return x * 2\r\n",
    ] * 15
    tok = Tokenizer.train(docs, vocab_size=280)
    cfg = {
        "dim": 64,
        "n_layers": 2,
        "n_heads": 2,
        "ffn_dim": 128,
        "vocab_size": tok.vocab_size,
        "max_seq": 32,
        "norm_eps": 1e-5,
        "rope_base": 10000.0,
    }
    weights = make_random(seed=20261220, config=cfg)

    vocab_v2_path = export_vocab(tok, seed_dir / "base_v2.vocab", version=2)
    vocab_v1_path = export_vocab(tok, seed_dir / "base_v1.vocab", version=1)
    v2_sha = sha256_file(vocab_v2_path)

    f32_hashed = export_xlm(weights, seed_dir / "base_f32_hashed.xlm", quant="f32", vocab_sha256=v2_sha)
    f32_unhashed = export_xlm(weights, seed_dir / "base_f32_nohash.xlm", quant="f32", vocab_sha256=None)
    q8_hashed = export_xlm(
        weights, seed_dir / "base_q8_hashed.xlm", quant="q8", group_size=32, vocab_sha256=v2_sha
    )
    q4_hashed = export_xlm(
        weights, seed_dir / "base_q4_hashed.xlm", weight_type="q4", group_size=32, vocab_sha256=v2_sha
    )
    q4_gs8_unhashed = export_xlm(
        weights, seed_dir / "base_q4_gs8_nohash.xlm", weight_type="q4", group_size=8, vocab_sha256=None
    )

    q4_hashed_bytes = q4_hashed.read_bytes()
    q4_gs8_bytes = q4_gs8_unhashed.read_bytes()

    # W4 seed artifacts: deterministic EOS-forcing tiny model (f32 & q4) + missing/dup-special vocabs
    eos_dim = 8
    eos_cfg = {
        "dim": eos_dim,
        "n_layers": 1,
        "n_heads": 2,
        "ffn_dim": eos_dim,
        "vocab_size": tok.vocab_size,
        "max_seq": 32,
        "norm_eps": 1e-5,
        "rope_base": 10000.0,
    }
    tok_emb = np.zeros((tok.vocab_size, eos_dim), dtype=np.float32)
    nl_id = tok.encode("\n", allow_special=False)[0]
    eos_chain = [
        nl_id,
        ord("O"),
        tok.special_id("<|calc|>"),
        ord("K"),
        tok.special_id("<|eos|>"),
        ord("!"),
    ]
    for idx, tid in enumerate(eos_chain):
        tok_emb[tid, idx] = 1.0
    w1 = np.zeros((eos_dim, eos_dim), dtype=np.float32)
    w3 = np.zeros((eos_dim, eos_dim), dtype=np.float32)
    w2 = np.zeros((eos_dim, eos_dim), dtype=np.float32)
    for idx in range(len(eos_chain)):
        w1[idx, idx] = 1.0
        w3[idx, idx] = 1.0
    for idx in range(len(eos_chain) - 1):
        w2[idx + 1, idx] = 10.0
    w2[len(eos_chain) - 1, len(eos_chain) - 1] = 10.0
    eos_weights = {
        "config": eos_cfg,
        "tok_emb": tok_emb,
        "layers.0.attn_norm": np.ones(eos_dim, dtype=np.float32),
        "layers.0.wqkv": np.zeros((3 * eos_dim, eos_dim), dtype=np.float32),
        "layers.0.wo": np.zeros((eos_dim, eos_dim), dtype=np.float32),
        "layers.0.mlp_norm": np.ones(eos_dim, dtype=np.float32),
        "layers.0.w1": w1,
        "layers.0.w3": w3,
        "layers.0.w2": w2,
        "final_norm": np.ones(eos_dim, dtype=np.float32),
    }
    eos_f32 = export_xlm(eos_weights, seed_dir / "eos_f32.xlm", quant="f32", vocab_sha256=v2_sha)
    eos_q4 = export_xlm(eos_weights, seed_dir / "eos_q4.xlm", weight_type="q4", group_size=8, vocab_sha256=v2_sha)
    eos_f32_unhashed = export_xlm(eos_weights, seed_dir / "eos_f32_nohash.xlm", quant="f32", vocab_sha256=None)

    no_eos_tok = Tokenizer(merges=list(tok._merges), special_tokens=["<|user|>", "<|assistant|>"])
    no_user_tok = Tokenizer(merges=list(tok._merges), special_tokens=["<|eos|>", "<|assistant|>"])
    no_asst_tok = Tokenizer(merges=list(tok._merges), special_tokens=["<|eos|>", "<|user|>"])
    vocab_no_eos_path = export_vocab(no_eos_tok, seed_dir / "no_eos.vocab", version=2)
    vocab_no_user_path = export_vocab(no_user_tok, seed_dir / "no_user.vocab", version=2)
    vocab_no_asst_path = export_vocab(no_asst_tok, seed_dir / "no_asst.vocab", version=2)

    vocab_dup_eos_path = seed_dir / "dup_eos.vocab"
    dup_slices = [bytes([i]) for i in range(256)] + [b"<|user|>", b"<|assistant|>", b"<|eos|>", b"<|eos|>"]
    dup_pool = b"".join(dup_slices)
    dup_offs = [0]
    for s in dup_slices:
        dup_offs.append(dup_offs[-1] + len(s))
    vocab_dup_eos_path.write_bytes(
        struct.pack("<4s4I", b"XLV1", 2, len(dup_slices), len(dup_pool), 0)
        + np.asarray(dup_offs, dtype="<u4").tobytes()
        + dup_pool
    )
    no_eos_cfg = dict(cfg, vocab_size=no_eos_tok.vocab_size)
    no_eos_f32 = export_xlm(
        make_random(seed=20261221, config=no_eos_cfg),
        seed_dir / "no_eos_f32.xlm",
        quant="f32",
        vocab_sha256=sha256_file(vocab_no_eos_path),
    )

    # W6 seed artifacts: deterministic calc-chain & calc-loop models + missing/dup calc-special vocabs
    c_id = tok.special_id("<|calc|>")
    r_id = tok.special_id("<|result|>")
    end_id = tok.special_id("<|end_calc|>")
    eos_id = tok.special_id("<|eos|>")

    def _build_markov(transitions: dict[int, int], max_seq: int) -> dict[str, Any]:
        dim = 16
        nodes = list(dict.fromkeys(list(transitions.keys()) + list(transitions.values())))
        n2i = {tid: i for i, tid in enumerate(nodes)}
        emb = np.zeros((tok.vocab_size, dim), dtype=np.float32)
        for tid, i in n2i.items():
            emb[tid, i] = 1.0
        mw1 = np.zeros((dim, dim), dtype=np.float32)
        mw3 = np.zeros((dim, dim), dtype=np.float32)
        mw2 = np.zeros((dim, dim), dtype=np.float32)
        for src, dst in transitions.items():
            si, di = n2i[src], n2i[dst]
            mw1[si, si] = 1.0
            mw3[si, si] = 1.0
            mw2[di, si] = 10.0
        return {
            "config": {
                "dim": dim,
                "n_layers": 1,
                "n_heads": 2,
                "ffn_dim": dim,
                "vocab_size": tok.vocab_size,
                "max_seq": max_seq,
                "norm_eps": 1e-5,
                "rope_base": 10000.0,
            },
            "tok_emb": emb,
            "layers.0.attn_norm": np.ones(dim, dtype=np.float32),
            "layers.0.wqkv": np.zeros((3 * dim, dim), dtype=np.float32),
            "layers.0.wo": np.zeros((dim, dim), dtype=np.float32),
            "layers.0.mlp_norm": np.ones(dim, dtype=np.float32),
            "layers.0.w1": mw1,
            "layers.0.w3": mw3,
            "layers.0.w2": mw2,
            "final_norm": np.ones(dim, dtype=np.float32),
        }

    calc_chain_w = _build_markov(
        {
            nl_id: c_id,
            c_id: ord("6"),
            ord("6"): ord("*"),
            ord("*"): ord("7"),
            ord("7"): r_id,
            r_id: ord("Z"),
            ord("Z"): eos_id,
            end_id: ord("!"),
            ord("!"): eos_id,
            eos_id: ord("!"),
            ord("Q"): r_id,
        },
        max_seq=64,
    )
    calc_loop_w = _build_markov(
        {
            nl_id: c_id,
            c_id: ord("1"),
            ord("1"): ord("+"),
            ord("+"): ord("2"),
            ord("2"): r_id,
            r_id: c_id,
            end_id: c_id,
        },
        max_seq=160,
    )
    calc_loop_maxseq40_w = _build_markov(
        {
            nl_id: c_id,
            c_id: ord("1"),
            ord("1"): ord("+"),
            ord("+"): ord("2"),
            ord("2"): r_id,
            r_id: c_id,
            end_id: c_id,
        },
        max_seq=40,
    )
    # Emits division-by-zero error call: \n -> <|calc|> -> '9' -> '1' -> '/' -> '0' -> <|result|> ; <|end_calc|> -> <|eos|>
    calc_nested_err_w = _build_markov(
        {
            nl_id: c_id,
            c_id: ord("9"),
            ord("9"): ord("1"),
            ord("1"): ord("/"),
            ord("/"): ord("0"),
            ord("0"): r_id,
            r_id: ord("Z"),
            ord("Z"): eos_id,
            end_id: eos_id,
            eos_id: ord("!"),
        },
        max_seq=64,
    )
    calc_chain_f32 = export_xlm(calc_chain_w, seed_dir / "calc_chain_f32.xlm", quant="f32", vocab_sha256=v2_sha)
    calc_chain_q4 = export_xlm(
        calc_chain_w, seed_dir / "calc_chain_q4.xlm", weight_type="q4", group_size=8, vocab_sha256=v2_sha
    )
    calc_loop_f32 = export_xlm(calc_loop_w, seed_dir / "calc_loop_f32.xlm", quant="f32", vocab_sha256=v2_sha)
    calc_loop_maxseq40_f32 = export_xlm(
        calc_loop_maxseq40_w, seed_dir / "calc_loop_maxseq40_f32.xlm", quant="f32", vocab_sha256=v2_sha
    )
    calc_nested_err_f32 = export_xlm(
        calc_nested_err_w, seed_dir / "calc_nested_err_f32.xlm", quant="f32", vocab_sha256=v2_sha
    )

    no_calc_tok = Tokenizer(
        merges=list(tok._merges), special_tokens=["<|eos|>", "<|user|>", "<|assistant|>", "<|result|>", "<|end_calc|>"]
    )
    no_res_tok = Tokenizer(
        merges=list(tok._merges), special_tokens=["<|eos|>", "<|user|>", "<|assistant|>", "<|calc|>", "<|end_calc|>"]
    )
    no_end_tok = Tokenizer(
        merges=list(tok._merges), special_tokens=["<|eos|>", "<|user|>", "<|assistant|>", "<|calc|>", "<|result|>"]
    )
    vocab_no_calc_path = export_vocab(no_calc_tok, seed_dir / "no_calc.vocab", version=2)
    vocab_no_res_path = export_vocab(no_res_tok, seed_dir / "no_res.vocab", version=2)
    vocab_no_end_path = export_vocab(no_end_tok, seed_dir / "no_end.vocab", version=2)

    vocab_dup_calc_path = seed_dir / "dup_calc.vocab"
    dc_slices = [bytes([i]) for i in range(256)] + [b"<|calc|>", b"<|calc|>", b"<|result|>", b"<|end_calc|>"]
    dc_pool = b"".join(dc_slices)
    dc_offs = [0]
    for s in dc_slices:
        dc_offs.append(dc_offs[-1] + len(s))
    vocab_dup_calc_path.write_bytes(
        struct.pack("<4s4I", b"XLV1", 2, len(dc_slices), len(dc_pool), 0)
        + np.asarray(dc_offs, dtype="<u4").tobytes()
        + dc_pool
    )
    no_calc_f32 = export_xlm(
        make_random(seed=20261226, config=dict(cfg, vocab_size=no_calc_tok.vocab_size)),
        seed_dir / "no_calc_f32.xlm",
        quant="f32",
        vocab_sha256=sha256_file(vocab_no_calc_path),
    )

    return {
        "cfg": cfg,
        "f32_hashed_path": str(f32_hashed),
        "f32_unhashed_path": str(f32_unhashed),
        "q8_hashed_path": str(q8_hashed),
        "q4_hashed_path": str(q4_hashed),
        "q4_gs8_unhashed_path": str(q4_gs8_unhashed),
        "eos_f32_path": str(eos_f32),
        "eos_q4_path": str(eos_q4),
        "eos_f32_unhashed_path": str(eos_f32_unhashed),
        "no_eos_f32_path": str(no_eos_f32),
        "calc_chain_f32_path": str(calc_chain_f32),
        "calc_chain_q4_path": str(calc_chain_q4),
        "calc_loop_f32_path": str(calc_loop_f32),
        "calc_loop_maxseq40_f32_path": str(calc_loop_maxseq40_f32),
        "calc_nested_err_f32_path": str(calc_nested_err_f32),
        "no_calc_f32_path": str(no_calc_f32),
        "vocab_v2_path": str(vocab_v2_path),
        "vocab_v1_path": str(vocab_v1_path),
        "vocab_no_eos_path": str(vocab_no_eos_path),
        "vocab_no_user_path": str(vocab_no_user_path),
        "vocab_no_asst_path": str(vocab_no_asst_path),
        "vocab_dup_eos_path": str(vocab_dup_eos_path),
        "vocab_no_calc_path": str(vocab_no_calc_path),
        "vocab_no_res_path": str(vocab_no_res_path),
        "vocab_no_end_path": str(vocab_no_end_path),
        "vocab_dup_calc_path": str(vocab_dup_calc_path),
        "calc_special_ids": [c_id, r_id, end_id],
        "f32_hashed_bytes": f32_hashed.read_bytes(),
        "f32_unhashed_bytes": f32_unhashed.read_bytes(),
        "q8_hashed_bytes": q8_hashed.read_bytes(),
        "q4_hashed_bytes": q4_hashed_bytes,
        "q4_gs8_unhashed_bytes": q4_gs8_bytes,
        "eos_f32_bytes": eos_f32.read_bytes(),
        "calc_chain_f32_bytes": calc_chain_f32.read_bytes(),
        "vocab_v2_bytes": vocab_v2_path.read_bytes(),
        "vocab_v1_bytes": vocab_v1_path.read_bytes(),
        "f32_hashed_sha": _sha256_hex(f32_hashed.read_bytes()),
        "q4_hashed_sha": _sha256_hex(q4_hashed_bytes),
        "eos_f32_sha": _sha256_hex(eos_f32.read_bytes()),
        "q4_gs32_spans": _q4_tensor_spans(cfg, 32),
        "q4_gs8_spans": _q4_tensor_spans(cfg, 8),
        "v2_sha_hex": v2_sha,
    }


def _patch_u32(buf: bytearray, offset: int, val: int) -> None:
    struct.pack_into("<I", buf, offset, val & 0xFFFFFFFF)


def _patch_f32(buf: bytearray, offset: int, val: float) -> None:
    struct.pack_into("<f", buf, offset, val)


def _generate_case(
    case_id: int,
    file_cases: int,
    base_seed: int,
    seeds: dict[str, Any],
    work_dir: Path,
) -> tuple[str, list[str], bool]:
    """Build deterministic mutated inputs and return (family, argv_after_bin, must_reject).

    Cases [0, file_cases) strictly mutate .xlm or .vocab files (15 sub-slots: 0..14).
    Cases [file_cases, total) fuzz --text / --text-file / --encode-batch and CLI values (slots 15..19).
    """
    rng = random.Random(base_seed * 1_000_003 + case_id)
    if case_id < file_cases:
        family_idx = case_id % 15
        use_q8_flag = bool((case_id // 15) & 1)
    else:
        family_idx = 15 + ((case_id - file_cases) % 5)
        use_q8_flag = bool(case_id & 1)
    cfg = seeds["cfg"]
    vocab_size = int(cfg["vocab_size"])
    max_seq = int(cfg["max_seq"])

    xlm_mut_path = work_dir / "mut.xlm"
    voc_mut_path = work_dir / "mut.vocab"
    txt_mut_path = work_dir / "mut.txt"
    batch_mut_path = work_dir / "mut.batch"

    # 0..3: .xlm bit/byte flips (header + payload, exercising forward pass on NaN/Inf weights)
    if family_idx in (0, 1, 2, 3):
        src = seeds["q8_hashed_bytes"] if use_q8_flag else seeds["f32_hashed_bytes"]
        buf = bytearray(src)
        n_flips = rng.randint(1, 16)
        if family_idx == 0:
            # Random header bit flips (0..255); some flips (e.g. max_seq, rope_base mantissa) stay legal
            for _ in range(n_flips):
                pos = rng.randrange(0, 256)
                buf[pos] ^= 1 << rng.randrange(0, 8)
        else:
            # Payload flips & special float injections (NaN, Inf, -Inf, subnormals, -128 int8)
            for _ in range(n_flips):
                pos = rng.randrange(256, len(buf))
                buf[pos] ^= rng.randint(1, 255)
            if rng.random() < 0.5 and len(buf) >= 264:
                pos = rng.randrange(256, len(buf) - 4, 4)
                special_u32 = rng.choice([0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x80000000, 0x7F7FFFFF])
                _patch_u32(buf, pos, special_u32)
        must_reject = False
        xlm_mut_path.write_bytes(bytes(buf))
        extra: list[str] = ["--ids", "1,2,3", "--steps", str(rng.choice([0, 1, 2])), "--threads", "1"]
        if rng.random() < 0.5:
            extra.extend(["--temp", "0.8", "--top-p", "0.9", "--seed", str(case_id)])
        if rng.random() < 0.4:
            extra.extend(["--vocab", seeds["vocab_v2_path"]])
        if rng.random() < 0.25 and bytes(buf) != src:
            # Pass original SHA-256 against mutated file -> guaranteed mismatch rejection!
            orig_sha = _sha256_hex(src)
            extra.extend(["--sha256", orig_sha])
            must_reject = True
        return ("xlm_bitflip", [str(xlm_mut_path), *extra], must_reject)

    # 4..6: .xlm truncation & extension
    if family_idx in (4, 5, 6):
        src = seeds["q8_hashed_bytes"] if use_q8_flag else seeds["f32_hashed_bytes"]
        mode = rng.randrange(4)
        if mode == 0:
            # Truncate inside header (0..255 bytes)
            cut = rng.randrange(0, 256)
            data = src[:cut]
        elif mode == 1:
            # Truncate inside tensor payload (256..len-1)
            cut = rng.randrange(256, len(src))
            data = src[:cut]
        elif mode == 2:
            # Off-by-1 truncation or extension
            data = src[:-1] if rng.random() < 0.5 else (src + b"\x00")
        else:
            # Extension by 1..4096 random bytes
            ext_len = rng.randint(1, 4096)
            data = src + rng.randbytes(ext_len)
        xlm_mut_path.write_bytes(data)
        return ("xlm_trunc_ext", [str(xlm_mut_path), "--ids", "1,2", "--steps", "1", "--threads", "1"], True)

    # 7..10: .xlm header-field edits & S1-E hard limits
    if family_idx in (7, 8, 9, 10):
        use_q8 = use_q8_flag
        src = seeds["q8_hashed_bytes"] if use_q8 else seeds["f32_hashed_bytes"]
        buf = bytearray(src)
        edit_kind = rng.randrange(19)
        if edit_kind == 0:
            buf[0:4] = rng.choice([b"XLM0", b"XLM2", b"\x00\x00\x00\x00", b"XLV1", rng.randbytes(4)])
            if bytes(buf[0:4]) == b"XLM1":
                buf[0] = ord("Z")
        elif edit_kind == 1:
            _patch_u32(buf, 4, rng.choice([0, 2, 99, 0xFFFFFFFF]))
        elif edit_kind == 2:
            _patch_u32(buf, 8, rng.choice([3, 4, 255, 0xFFFFFFFF]))
        elif edit_kind == 3:
            # dim limits: 0, MAX_DIM + 1, odd, huge
            _patch_u32(buf, 12, rng.choice([0, 1, 63, MAX_DIM + 1, MAX_DIM + 64, 0xFFFFFFFF]))
        elif edit_kind == 4:
            # n_layers limits: 0, MAX_LAYERS + 1, huge
            _patch_u32(buf, 16, rng.choice([0, MAX_LAYERS + 1, 1000, 0xFFFFFFFF]))
        elif edit_kind == 5:
            # n_heads limits: 0, MAX_HEADS + 1, indivisible, odd head_dim
            _patch_u32(buf, 20, rng.choice([0, 3, 64, MAX_HEADS + 1, 0xFFFFFFFF]))
        elif edit_kind == 6:
            # ffn_dim limits: 0, MAX_FFN_DIM + 1, huge
            _patch_u32(buf, 24, rng.choice([0, MAX_FFN_DIM + 1, 100000, 0xFFFFFFFF]))
        elif edit_kind == 7:
            # vocab_size limits: 0, MAX_VOCAB_SIZE + 1, huge
            _patch_u32(buf, 28, rng.choice([0, MAX_VOCAB_SIZE + 1, 1000000, 0xFFFFFFFF]))
        elif edit_kind == 8:
            # max_seq limits: 0, MAX_SEQ_LEN + 1, huge (note: max_seq doesn't change file size!)
            _patch_u32(buf, 32, rng.choice([0, MAX_SEQ_LEN + 1, 65536, 0xFFFFFFFF]))
        elif edit_kind == 9:
            # group_size limits
            if use_q8:
                _patch_u32(buf, 36, rng.choice([0, 3, 7, MAX_GROUP_SIZE + 1, 8192, 0xFFFFFFFF]))
            else:
                _patch_u32(buf, 36, rng.choice([1, 64, MAX_GROUP_SIZE, 0xFFFFFFFF]))
        elif edit_kind == 10:
            # norm_eps invalid: 0, negative, NaN, +Inf, -Inf
            bad_f = rng.choice([0.0, -0.0, -1e-5, -100.0, float("nan"), float("inf"), float("-inf")])
            _patch_f32(buf, 40, bad_f)
        elif edit_kind == 11:
            # rope_base invalid: 0, negative, NaN, +Inf, -Inf
            bad_f = rng.choice([0.0, -0.0, -10000.0, float("nan"), float("inf"), float("-inf")])
            _patch_f32(buf, 44, bad_f)
        elif edit_kind == 12:
            # Reserved bytes 80..255 non-zero
            rpos = rng.randrange(80, 256)
            buf[rpos] = rng.randint(1, 255)
        elif edit_kind == 13:
            # Tamper vocab_sha256 (bytes 48..79) and pass --vocab -> must reject!
            hpos = rng.randrange(48, 80)
            buf[hpos] ^= 1 << rng.randrange(0, 8)
            xlm_mut_path.write_bytes(bytes(buf))
            return (
                "xlm_header_vocab_sha",
                [str(xlm_mut_path), "--vocab", seeds["vocab_v2_path"], "--ids", "1,2", "--steps", "1", "--threads", "1"],
                True,
            )
        elif edit_kind == 14:
            # Max valid limits simultaneously -> file size mismatch against compact file
            _patch_u32(buf, 12, MAX_DIM)
            _patch_u32(buf, 16, MAX_LAYERS)
            _patch_u32(buf, 20, MAX_HEADS)
            _patch_u32(buf, 24, MAX_FFN_DIM)
            _patch_u32(buf, 28, MAX_VOCAB_SIZE)
            _patch_u32(buf, 32, MAX_SEQ_LEN)
            if use_q8:
                _patch_u32(buf, 36, MAX_GROUP_SIZE)
        elif edit_kind == 15:
            # Integer overflow attack on header dimensions
            for off in (12, 16, 20, 24, 28, 32):
                _patch_u32(buf, off, rng.choice([0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]))
        elif edit_kind == 16:
            # Odd head_dim (e.g., dim=66, n_heads=2 -> head_dim=33)
            _patch_u32(buf, 12, 66)
            _patch_u32(buf, 20, 2)
        elif edit_kind == 17:
            # head_dim == 0 or dim < n_heads (dim=4, n_heads=8)
            _patch_u32(buf, 12, 4)
            _patch_u32(buf, 20, 8)
        else:
            # Random 256-byte garbage header with XLM1 magic
            buf[:256] = b"XLM1" + struct.pack("<I", 1) + rng.randbytes(248)
        xlm_mut_path.write_bytes(bytes(buf))
        return ("xlm_header", [str(xlm_mut_path), "--ids", "1,2", "--steps", "1", "--threads", "1"], True)

    # 11..14 (20%): .vocab v1 & v2 corruption (both hash-blocked and hash-bypassed deep parser fuzzing)
    if family_idx in (11, 12, 13, 14):
        use_v2 = (family_idx != 11)
        vsrc = seeds["vocab_v2_bytes"] if use_v2 else seeds["vocab_v1_bytes"]
        vbuf = bytearray(vsrc)
        vkind = rng.randrange(12)
        must_reject = True

        if vkind == 0:
            # Truncated .vocab
            vbuf = vbuf[: rng.randrange(0, len(vbuf))]
        elif vkind == 1:
            # Extended .vocab
            vbuf.extend(rng.randbytes(rng.randint(1, 512)))
        elif vkind == 2:
            # Bad magic or bad version
            if rng.random() < 0.5:
                vbuf[0:4] = rng.choice([b"XLM1", b"BAD!", b"\x00\x00\x00\x00"])
            else:
                _patch_u32(vbuf, 4, rng.choice([0, 3, 99, 0xFFFFFFFF]))
        elif vkind == 3:
            # Wrong vocab_size or > MAX_VOCAB_SIZE
            _patch_u32(vbuf, 8, rng.choice([0, vocab_size - 1, vocab_size + 1, MAX_VOCAB_SIZE + 1, 0xFFFFFFFF]))
        elif vkind == 4:
            # Huge total_bytes (> 64 MiB or overflow)
            _patch_u32(vbuf, 12, rng.choice([64 * 1024 * 1024 + 1, 0x7FFFFFFF, 0xFFFFFFFF]))
        elif vkind == 5:
            # Corrupt offset table entry (strictly non-monotonic or OOB for both v1 and v2)
            hdr_sz = 20 if use_v2 else 16
            total_b = struct.unpack_from("<I", vbuf, 12)[0]
            tok_idx = rng.randrange(0, vocab_size + 1)
            if tok_idx == 0:
                _patch_u32(vbuf, hdr_sz, rng.choice([1, total_b + 1, 0xFFFFFFFF]))
            else:
                _patch_u32(vbuf, hdr_sz + tok_idx * 4, rng.choice([total_b + 1, total_b + 999, 0xFFFFFFFF]))
        elif vkind == 6 and use_v2:
            # Corrupt n_merges in v2 header
            _patch_u32(vbuf, 16, rng.choice([vocab_size, MAX_VOCAB_SIZE, 0xFFFFFFFF]))
        elif vkind == 7 and use_v2:
            # Corrupt raw byte entry 0..255 in pool so byte token != raw byte
            hdr_sz = 20
            pool_off = hdr_sz + (vocab_size + 1) * 4
            b_idx = rng.randrange(0, 256)
            vbuf[pool_off + b_idx] ^= 0xFF
        elif vkind == 8 and use_v2:
            # Corrupt merge pair (a, b) -> forward/self cycle or byte mismatch
            n_merges = struct.unpack_from("<I", vbuf, 16)[0]
            if n_merges > 0:
                total_b = struct.unpack_from("<I", vbuf, 12)[0]
                m_off = 20 + (vocab_size + 1) * 4 + total_b
                m_idx = rng.randrange(0, n_merges)
                bad_id = rng.choice([256 + m_idx, 256 + m_idx + 5, vocab_size, 0xFFFFFFFF, 0])
                _patch_u32(vbuf, m_off + m_idx * 8, bad_id)
                if bytes(vbuf) == vsrc:
                    _patch_u32(vbuf, m_off + m_idx * 8 + 4, 256 + m_idx)
        elif vkind == 9 and use_v2:
            # Duplicate merge pair
            n_merges = struct.unpack_from("<I", vbuf, 16)[0]
            if n_merges >= 2:
                total_b = struct.unpack_from("<I", vbuf, 12)[0]
                m_off = 20 + (vocab_size + 1) * 4 + total_b
                vbuf[m_off + 8 : m_off + 16] = vbuf[m_off : m_off + 8]
        elif vkind == 10 and not use_v2:
            # Corrupt arbitrary bytes inside v1 pool (invalid UTF-8 bytes during decode!)
            hdr_sz = 16
            pool_off = hdr_sz + (vocab_size + 1) * 4
            if len(vbuf) > pool_off:
                for _ in range(rng.randint(1, 20)):
                    p = rng.randrange(pool_off, len(vbuf))
                    vbuf[p] = rng.choice([0x80, 0xBF, 0xC0, 0xC1, 0xED, 0xF5, 0xFF, 0x00])
                must_reject = False  # valid v1 pool bytes with invalid UTF-8 must decode safely via U+FFFD!
        else:
            # Random bit flips anywhere in .vocab
            for _ in range(rng.randint(1, 12)):
                p = rng.randrange(0, len(vbuf))
                vbuf[p] ^= 1 << rng.randrange(0, 8)
            must_reject = False  # could hit unused special-token byte in v1, or reject cleanly

        voc_bytes = bytes(vbuf)
        voc_mut_path.write_bytes(voc_bytes)

        # In 75% of cases, use unhashed model (or update model header hash) so parser is reached deeply!
        bypass_hash = (case_id % 4 != 0)
        if not bypass_hash:
            model_arg = seeds["f32_hashed_path"]
            if voc_bytes != seeds["vocab_v2_bytes"]:
                must_reject = True
        else:
            if rng.random() < 0.5:
                model_arg = seeds["f32_unhashed_path"]
            else:
                mbuf = bytearray(seeds["f32_unhashed_bytes"])
                d = _sha256_bytes(voc_bytes)
                if d != b"\x00" * 32:
                    mbuf[48:80] = d
                xlm_mut_path.write_bytes(bytes(mbuf))
                model_arg = str(xlm_mut_path)

        if use_v2 and rng.random() < 0.5:
            args = [model_arg, "--vocab", str(voc_mut_path), "--text", "Hello 's 123 🚀", "--steps", "2", "--threads", "1"]
        else:
            args = [model_arg, "--vocab", str(voc_mut_path), "--ids", "1,2,260", "--steps", "3", "--threads", "1"]
        return ("vocab_mutation", args, must_reject)

    # 15..16 (10%): --text / --text-file / --encode-batch UTF-8 & prompt-cap fuzzing
    if family_idx in (15, 16):
        tkind = rng.randrange(7)
        if tkind == 0:
            # Invalid UTF-8 sequences in --text-file (overlong, surrogate, >10FFFF, lone continuation, truncated)
            bad_seqs = [
                b"\x80",
                b"\xc0\x80",
                b"\xc1\xbf",
                b"\xe0\x80\x80",
                b"\xed\xa0\x80",  # U+D800 surrogate
                b"\xed\xbf\xbf",  # U+DFFF surrogate
                b"\xf0\x80\x80\x80",
                b"\xf4\x90\x80\x80",  # U+110000 (> max Unicode)
                b"\xf5\x80\x80\x80",
                b"\xff",
                b"valid prefix \xe2\x82",  # truncated 3-byte
                b"valid prefix \xf0\x9f\x9a",  # truncated 4-byte
            ]
            # Place random prefix BEFORE the broken UTF-8 sequence so truncated tails stay truncated
            prefix = b"valid prefix " + bytes(rng.randint(0x20, 0x7E) for _ in range(rng.randint(0, 12)))
            payload = prefix + rng.choice(bad_seqs)
            txt_mut_path.write_bytes(payload)
            return (
                "text_bad_utf8",
                [seeds["f32_hashed_path"], "--vocab", seeds["vocab_v2_path"], "--text-file", str(txt_mut_path), "--steps", "1", "--threads", "1"],
                True,
            )
        if tkind == 1:
            # Empty prompt "" in model mode -> 0 tokens -> must reject cleanly
            txt_mut_path.write_bytes(b"")
            return (
                "text_empty_model",
                [seeds["f32_hashed_path"], "--vocab", seeds["vocab_v2_path"], "--text-file", str(txt_mut_path), "--steps", "1", "--threads", "1"],
                True,
            )
        if tkind == 2:
            # Prompt text encoding to > max_seq (32) tokens -> must reject cleanly
            # Digits never merge in DEFAULT_PATTERN, so 33+ digits guarantee >= 33 tokens > max_seq=32!
            digits = "".join(str(i % 10) for i in range(max_seq + rng.randint(1, 80))).encode("utf-8")
            txt_mut_path.write_bytes(digits)
            return (
                "text_exceeds_max_seq",
                [seeds["f32_hashed_path"], "--vocab", seeds["vocab_v2_path"], "--text-file", str(txt_mut_path), "--steps", "1", "--threads", "1"],
                True,
            )
        if tkind == 3:
            # --text with legacy v1 .vocab (no merges) -> must reject cleanly
            return (
                "text_with_v1_vocab",
                [seeds["f32_unhashed_path"], "--vocab", seeds["vocab_v1_path"], "--text", "hello", "--steps", "1", "--threads", "1"],
                True,
            )
        if tkind == 4:
            # Corrupted --encode-batch binary file (truncated length or huge length or bad UTF-8 inside batch)
            sub = rng.randrange(3)
            if sub == 0:
                bdata = b"\x01\x02\x03"  # < 4 bytes length prefix
            elif sub == 1:
                bdata = struct.pack("<I", rng.choice([100, 0xFFFFFFFF])) + b"short"
            else:
                bdata = struct.pack("<I", 5) + b"hello" + struct.pack("<I", 3) + b"\xed\xa0\x80"
            batch_mut_path.write_bytes(bdata)
            return (
                "encode_batch_corrupt",
                ["--encode-batch", str(batch_mut_path), "--vocab", seeds["vocab_v2_path"]],
                True,
            )
        if tkind == 5:
            # Valid tricky UTF-8 with embedded NUL bytes, 'ſ, Hindi, emoji under ASan
            valid_samples = [
                b"\x00",
                b"a\x00b\x00's '\xc5\xbf \xe0\xa4\x95 \xf0\x9f\x9a\x80",
                b"   \t\t  word\r\n123",
            ]
            txt_mut_path.write_bytes(rng.choice(valid_samples))
            return (
                "text_valid_edge_asan",
                [seeds["f32_hashed_path"], "--vocab", seeds["vocab_v2_path"], "--text-file", str(txt_mut_path), "--steps", "1", "--threads", "1"],
                False,
            )
        # Random raw bytes in --encode-only --text-file (valid if ASCII/valid UTF-8, rejected if invalid UTF-8)
        raw_b = rng.randbytes(rng.randint(0, 128))
        try:
            raw_b.decode("utf-8", errors="strict")
            is_valid_utf8 = True
        except UnicodeDecodeError:
            is_valid_utf8 = False
        txt_mut_path.write_bytes(raw_b)
        return (
            "encode_only_randbytes",
            ["--encode-only", "--vocab", seeds["vocab_v2_path"], "--text-file", str(txt_mut_path)],
            not is_valid_utf8,
        )

    # 17..19 (15%): CLI value bounds, caps (max_seq), --sha256, and non-numeric rejection
    ckind = rng.randrange(11)
    mpath = seeds["f32_hashed_path"]
    if ckind == 0:
        # --steps > max_seq (32) or non-numeric / negative / overflow
        bad_steps = rng.choice([
            str(max_seq + 1),
            str(max_seq + 100),
            "-1",
            "+2",
            "abc",
            "",
            "3.5",
            "4294967296",
            "999999999999999999999",
        ])
        return ("cli_bad_steps", [mpath, "--ids", "1", "--steps", bad_steps], True)
    if ckind == 1:
        # Prompt --ids length > max_seq (32) -> must reject!
        n_toks = max_seq + rng.choice([1, 2, 50, 500])
        csv = ",".join("1" for _ in range(n_toks))
        return ("cli_prompt_exceeds_max_seq", [mpath, "--ids", csv, "--steps", "0"], True)
    if ckind == 2:
        # Prompt + steps - 1 > max_seq (e.g., prompt=20, steps=14 -> 33 > 32)
        p_len = rng.randint(2, max_seq)
        st = (max_seq - p_len) + rng.randint(2, 10)
        csv = ",".join("1" for _ in range(p_len))
        return ("cli_total_fwd_exceeds_max_seq", [mpath, "--ids", csv, "--steps", str(st)], True)
    if ckind == 3:
        # Malformed or out-of-range --ids
        bad_ids = rng.choice([
            "",
            ",1",
            "1,",
            "1,,2",
            "1,abc,2",
            "-1",
            "+1",
            " 1",
            str(vocab_size),
            str(vocab_size + 99),
            "4294967296",
        ])
        return ("cli_bad_ids", [mpath, "--ids", bad_ids, "--steps", "1"], True)
    if ckind == 4:
        # Invalid --temp
        bad_temp = rng.choice(["-0.01", "-1", "nan", "inf", "-inf", "1e100", "1e-46", "abc", "", " 0.5"])
        return ("cli_bad_temp", [mpath, "--ids", "1", "--steps", "1", "--temp", bad_temp], True)
    if ckind == 5:
        # Invalid --top-p
        bad_topp = rng.choice(["0", "0.0", "-0.5", "1.0001", "2.0", "nan", "inf", "1e-46", "xyz", ""])
        return ("cli_bad_topp", [mpath, "--ids", "1", "--steps", "1", "--top-p", bad_topp], True)
    if ckind == 6:
        # Invalid --seed
        bad_seed = rng.choice(["-1", "+1", "18446744073709551616", "1.5", "seed", "", " 0"])
        return ("cli_bad_seed", [mpath, "--ids", "1", "--steps", "1", "--seed", bad_seed], True)
    if ckind == 7:
        # Invalid --threads (0, >256, negative, non-numeric)
        bad_thr = rng.choice(["0", "257", "100000", "-1", "+2", "four", ""])
        return ("cli_bad_threads", [mpath, "--ids", "1", "--steps", "1", "--threads", bad_thr], True)
    if ckind == 8:
        # Invalid or mismatched --sha256
        real_sha = seeds["f32_hashed_sha"]
        pos = rng.randrange(0, 64)
        flipped_c = "0" if real_sha[pos] != "0" else "1"
        off_by_one = real_sha[:pos] + flipped_c + real_sha[pos + 1 :]
        bad_sha = rng.choice([
            off_by_one,
            real_sha[:63],
            real_sha + "0",
            "g" + real_sha[1:],
            " " + real_sha[1:],
            "",
        ])
        return ("cli_bad_sha256", [mpath, "--ids", "1", "--steps", "1", "--sha256", bad_sha], True)
    if ckind == 9:
        # Conflicting or incomplete CLI flags
        bad_argv = rng.choice([
            [mpath, "--ids", "1", "--text", "hi", "--vocab", seeds["vocab_v2_path"], "--steps", "1"],
            [mpath, "--text", "hi", "--steps", "1"],  # missing --vocab
            [mpath, "--ids", "1"],  # missing --steps
            ["--ids", "1", "--steps", "1"],  # missing model
            [mpath, "--ids", "1", "--steps", "1", "--unknown-flag"],
            ["--selftest", mpath],
            ["--encode-only", "--text", "hi"],  # missing --vocab
            ["--encode-only", "--vocab", seeds["vocab_v2_path"]],  # missing --text
        ])
        return ("cli_conflicting_flags", bad_argv, True)
    # Valid boundary CLI: exact max_seq prompt with --steps 0 or --steps 1, plus matching --sha256
    if rng.random() < 0.5:
        csv = ",".join(str(i % vocab_size) for i in range(max_seq))
        st = rng.choice(["0", "1"])
    else:
        csv = "1"
        st = str(max_seq)
    return (
        "cli_valid_boundary",
        [mpath, "--ids", csv, "--steps", st, "--sha256", seeds["f32_hashed_sha"], "--threads", "1"],
        False,
    )


def _generate_q4_case(
    q4_idx: int,
    base_seed: int,
    seeds: dict[str, Any],
    work_dir: Path,
) -> tuple[str, list[str], bool]:
    """Build deterministic q4-specific fuzz case (W3 security verification)."""
    rng = random.Random(base_seed * 1_000_033 + q4_idx)
    cfg = seeds["cfg"]
    vocab_size = int(cfg["vocab_size"])
    max_seq = int(cfg["max_seq"])
    slot = q4_idx % 20
    use_gs8 = bool((q4_idx // 20) & 1)

    src = seeds["q4_gs8_unhashed_bytes"] if use_gs8 else seeds["q4_hashed_bytes"]
    spans = seeds["q4_gs8_spans"] if use_gs8 else seeds["q4_gs32_spans"]
    xlm_mut_path = work_dir / "mut_q4.xlm"
    voc_mut_path = work_dir / "mut_q4.vocab"
    txt_mut_path = work_dir / "mut_q4.txt"

    # 0..4 (25%): Forbidden code 0 (-8) injection across all q4 tensors, low/high/both nibbles
    if slot in (0, 1, 2, 3, 4):
        buf = bytearray(src)
        sp = rng.choice(spans)
        pk_start = sp["packed_start"]
        pk_end = sp["packed_end"]
        loc_mode = rng.randrange(4)
        if loc_mode == 0:
            pos = pk_start
        elif loc_mode == 1:
            pos = pk_end - 1
        elif loc_mode == 2:
            pos = max(pk_start, pk_end - rng.randint(1, 8))
        else:
            pos = rng.randrange(pk_start, pk_end)
        nib_mode = rng.randrange(3)
        if nib_mode == 0:
            buf[pos] &= 0xF0  # low nibble = 0
        elif nib_mode == 1:
            buf[pos] &= 0x0F  # high nibble = 0
        else:
            buf[pos] = 0x00   # both nibbles = 0
        raw_out = bytes(buf)
        xlm_mut_path.write_bytes(raw_out)
        argv = [str(xlm_mut_path), "--ids", "1,2", "--steps", str(rng.choice([0, 1, 2])), "--threads", "1"]
        if rng.random() < 0.25:
            argv.extend(["--sha256", _sha256_hex(raw_out)])
        return ("q4_code0_injection", argv, True)

    # 5..9 (25%): q4 header-field edits (group_size even/bounds/divisibility + S1-E limits)
    if slot in (5, 6, 7, 8, 9):
        buf = bytearray(src)
        edit_kind = rng.randrange(19)
        if edit_kind == 0:
            buf[0:4] = rng.choice([b"XLM0", b"XLM2", b"\x00\x00\x00\x00", rng.randbytes(4)])
            if bytes(buf[0:4]) == b"XLM1":
                buf[0] = ord("Q")
        elif edit_kind == 1:
            _patch_u32(buf, 4, rng.choice([0, 2, 99, 0xFFFFFFFF]))
        elif edit_kind == 2:
            _patch_u32(buf, 8, rng.choice([3, 4, 255, 0xFFFFFFFF]))
        elif edit_kind == 3:
            _patch_u32(buf, 12, rng.choice([0, 1, 63, 66, MAX_DIM + 1, 0xFFFFFFFF]))
        elif edit_kind == 4:
            _patch_u32(buf, 16, rng.choice([0, MAX_LAYERS + 1, 1000, 0xFFFFFFFF]))
        elif edit_kind == 5:
            _patch_u32(buf, 20, rng.choice([0, 3, 64, MAX_HEADS + 1, 0xFFFFFFFF]))
        elif edit_kind == 6:
            _patch_u32(buf, 24, rng.choice([0, 127, MAX_FFN_DIM + 1, 0xFFFFFFFF]))
        elif edit_kind == 7:
            _patch_u32(buf, 28, rng.choice([0, MAX_VOCAB_SIZE + 1, 0xFFFFFFFF]))
        elif edit_kind == 8:
            _patch_u32(buf, 32, rng.choice([0, MAX_SEQ_LEN + 1, 0xFFFFFFFF]))
        elif edit_kind in (9, 10, 11):
            # Heavy focus on invalid q4 group_size: 0, 1, odd, indivisible, >4096, overflow
            bad_gs = rng.choice([0, 1, 3, 5, 6, 7, 10, 12, 15, 24, 33, 48, 65, 4097, 4098, 8192, 0xFFFFFFFF])
            _patch_u32(buf, 36, bad_gs)
        elif edit_kind == 12:
            _patch_f32(buf, 40, rng.choice([0.0, -1e-5, float("nan"), float("inf"), float("-inf")]))
        elif edit_kind == 13:
            _patch_f32(buf, 44, rng.choice([0.0, -10000.0, float("nan"), float("inf"), float("-inf")]))
        elif edit_kind == 14:
            buf[rng.randrange(80, 256)] = rng.randint(1, 255)
        elif edit_kind == 15:
            # Tamper vocab_sha256 on hashed q4 model + pass --vocab
            buf = bytearray(seeds["q4_hashed_bytes"])
            buf[rng.randrange(48, 80)] ^= 1 << rng.randrange(0, 8)
            xlm_mut_path.write_bytes(bytes(buf))
            return (
                "q4_header_vocab_sha",
                [str(xlm_mut_path), "--vocab", seeds["vocab_v2_path"], "--ids", "1,2", "--steps", "1", "--threads", "1"],
                True,
            )
        elif edit_kind == 16:
            # Switch weight_type to f32 or q8 on a q4 file -> size or group_size mismatch
            _patch_u32(buf, 8, rng.choice([0, 1]))
        elif edit_kind == 17:
            for off in (12, 16, 20, 24, 28, 32):
                _patch_u32(buf, off, rng.choice([0x7FFFFFFF, 0x80000000, 0xFFFFFFFF]))
        else:
            buf[:256] = b"XLM1" + struct.pack("<2I", 1, 2) + rng.randbytes(244)
        xlm_mut_path.write_bytes(bytes(buf))
        return ("q4_header", [str(xlm_mut_path), "--ids", "1,2", "--steps", "1", "--threads", "1"], True)

    # 10..13 (20%): q4 truncation & extension
    if slot in (10, 11, 12, 13):
        mode = rng.randrange(4)
        if mode == 0:
            data = src[: rng.randrange(0, 256)]
        elif mode == 1:
            data = src[: rng.randrange(256, len(src))]
        elif mode == 2:
            data = src[:-1] if rng.random() < 0.5 else (src + b"\x88")
        else:
            data = src + rng.randbytes(rng.randint(1, 4096))
        xlm_mut_path.write_bytes(data)
        return ("q4_trunc_ext", [str(xlm_mut_path), "--ids", "1,2", "--steps", "1", "--threads", "1"], True)

    # 14..15 (10%): q4 NaN/Inf/subnormal scale injection (packed nibbles remain valid -> exercises full forward + sampling!)
    if slot in (14, 15):
        buf = bytearray(src)
        for _ in range(rng.randint(1, 6)):
            sp = rng.choice(spans)
            pos = rng.randrange(sp["scale_start"], sp["scale_end"], 4)
            special_u32 = rng.choice([0x7FC00000, 0x7F800000, 0xFF800000, 0x00000001, 0x80000000, 0x7F7FFFFF, 0x00000000])
            _patch_u32(buf, pos, special_u32)
        xlm_mut_path.write_bytes(bytes(buf))
        thr = rng.choice(["1", "4"])
        extra = ["--ids", "1,2,3", "--steps", str(rng.choice([1, 2])), "--threads", thr]
        if rng.random() < 0.6:
            extra.extend(["--temp", "0.8", "--top-p", "0.9", "--seed", str(q4_idx)])
        if rng.random() < 0.4:
            extra.extend(["--vocab", seeds["vocab_v2_path"]])
        return ("q4_nan_scales", [str(xlm_mut_path), *extra], False)

    # 16..17 (10%): q4 random bit/byte flips across header and payload
    if slot in (16, 17):
        buf = bytearray(src)
        n_flips = rng.randint(1, 16)
        if slot == 16:
            for _ in range(n_flips):
                pos = rng.randrange(0, 256)
                buf[pos] ^= 1 << rng.randrange(0, 8)
        else:
            for _ in range(n_flips):
                pos = rng.randrange(256, len(buf))
                buf[pos] ^= rng.randint(1, 255)
        must_reject = False
        xlm_mut_path.write_bytes(bytes(buf))
        extra = ["--ids", "1,2,3", "--steps", str(rng.choice([0, 1, 2])), "--threads", "1"]
        if rng.random() < 0.5:
            extra.extend(["--temp", "0.8", "--top-p", "0.9", "--seed", str(q4_idx)])
        if rng.random() < 0.25 and bytes(buf) != src:
            extra.extend(["--sha256", _sha256_hex(src)])
            must_reject = True
        return ("q4_bitflip", [str(xlm_mut_path), *extra], must_reject)

    # 18..19 (10%): q4 + W2 protections (--sha256, .vocab corruption, --text, CLI bounds)
    sub = rng.randrange(5)
    mpath = seeds["q4_hashed_path"]
    if sub == 0:
        # Off-by-1 --sha256 on valid q4 file
        real_sha = seeds["q4_hashed_sha"]
        pos = rng.randrange(0, 64)
        flipped = "0" if real_sha[pos] != "0" else "1"
        bad_sha = real_sha[:pos] + flipped + real_sha[pos + 1 :]
        return ("q4_bad_sha256", [mpath, "--ids", "1,2", "--steps", "1", "--sha256", bad_sha], True)
    if sub == 1:
        # Corrupted .vocab against q4 file
        vbuf = bytearray(seeds["vocab_v2_bytes"])
        vbuf[rng.randrange(0, len(vbuf))] ^= rng.randint(1, 255)
        voc_mut_path.write_bytes(bytes(vbuf))
        return (
            "q4_bad_vocab",
            [mpath, "--vocab", str(voc_mut_path), "--ids", "1,2", "--steps", "1", "--threads", "1"],
            bytes(vbuf) != seeds["vocab_v2_bytes"],
        )
    if sub == 2:
        # Invalid UTF-8 --text-file against q4 file
        txt_mut_path.write_bytes(b"prefix " + rng.choice([b"\x80", b"\xed\xa0\x80", b"\xff", b"\xf0\x9f\x9a"]))
        return (
            "q4_bad_text_utf8",
            [mpath, "--vocab", seeds["vocab_v2_path"], "--text-file", str(txt_mut_path), "--steps", "1", "--threads", "1"],
            True,
        )
    if sub == 3:
        # Out-of-bounds CLI (--steps > max_seq or OOB token ID) on q4 file
        if rng.random() < 0.5:
            return ("q4_cli_bounds", [mpath, "--ids", "1,2", "--steps", str(max_seq + 1)], True)
        return ("q4_cli_bounds", [mpath, "--ids", str(vocab_size), "--steps", "1"], True)
    # Valid q4 end-to-end --text / boundary run with matching --sha256
    if rng.random() < 0.5:
        return (
            "q4_valid_text",
            [
                mpath,
                "--vocab",
                seeds["vocab_v2_path"],
                "--sha256",
                seeds["q4_hashed_sha"],
                "--text",
                "Hello 's 123 🚀",
                "--steps",
                "2",
                "--threads",
                rng.choice(["1", "4"]),
            ],
            False,
        )
    csv = ",".join(str(i % vocab_size) for i in range(max_seq))
    return (
        "q4_valid_boundary",
        [mpath, "--ids", csv, "--steps", "1", "--sha256", seeds["q4_hashed_sha"], "--threads", "1"],
        False,
    )


def _rand_hostile_chat_str(rng: random.Random, max_atoms: int = 12) -> str:
    atoms = [
        "",
        " ",
        "   ",
        "\t",
        "\n",
        "\r",
        "\r\n",
        "hello",
        " world",
        "12345",
        "'s",
        "'RE",
        "'ſ",
        "🚀",
        "👨‍👩‍👧‍👦",
        "日本語",
        "हिन्दी",
        "café",
        "<|user|>",
        "<|assistant|>",
        "<|eos|>",
        "<|bos|>",
        "<|pad|>",
        "<|calc|>",
        "<|result|>",
        "<|end_calc|>",
        "<|reserved_0|>",
        "<|reserved_7|>",
        "\x01",
        "\x07",
        "\x0b",
        "\x0c",
        "\x1b",
        "\x1f",
        "\x7f",
    ]
    k = rng.randint(0, max_atoms)
    return "".join(rng.choice(atoms) for _ in range(k))


def _rand_bad_utf8_argv(rng: random.Random) -> bytes:
    """Return NUL-free invalid UTF-8 bytes safe to pass directly in POSIX argv."""
    bad_chunks = [
        b"\x80",
        b"\xbf",
        b"\xc0\xaf",
        b"\xc1\x80",
        b"\xe0\x80\xaf",
        b"\xed\xa0\x80",
        b"\xed\xbf\xbf",
        b"\xf0\x80\x80\xaf",
        b"\xf4\x90\x80\x80",
        b"\xf5\x80\x80\x80",
        b"\xfe",
        b"\xff",
        b"\xf0\x9f\x9a",
        b"\xe2\x82",
        b"\xc2",
    ]
    prefix = rng.choice([b"", b"hi ", b"<|assistant|>\n", b"\n"])
    suffix = rng.choice([b"", b" tail", b"<|eos|>", b"\r\n"])
    return prefix + rng.choice(bad_chunks) + suffix


def _generate_chat_case(
    chat_idx: int,
    base_seed: int,
    seeds: dict[str, Any],
    work_dir: Path,
) -> tuple[str, list[Any], bool]:
    """Build deterministic W4 (--chat, --chat-ids-only, --stop-eos) fuzz cases."""
    rng = random.Random(base_seed * 1_000_037 + chat_idx)
    cfg = seeds["cfg"]
    max_seq = int(cfg["max_seq"])
    slot = chat_idx % 20

    xlm_mut_path = work_dir / "mut_chat.xlm"
    voc_mut_path = work_dir / "mut_chat.vocab"
    txt_mut_path = work_dir / "mut_chat.txt"
    dump_mut_path = work_dir / "mut_chat.logits"

    # 0..2 (15%): --chat-ids-only on hostile valid UTF-8 strings (including specials, emoji, controls, long strings)
    if slot in (0, 1, 2):
        s = _rand_hostile_chat_str(rng, max_atoms=40 if slot == 2 else 14)
        argv: list[Any] = ["--chat-ids-only", "--vocab", seeds["vocab_v2_path"], "--chat", s]
        if rng.random() < 0.25:
            argv.append("--bench")
        return ("w4_chat_ids_valid", argv, False)

    # 3..4 (10%): --chat-ids-only with invalid UTF-8 bytes in argv -> must reject
    if slot in (3, 4):
        bad_b = _rand_bad_utf8_argv(rng)
        return ("w4_chat_ids_bad_utf8", ["--chat-ids-only", "--vocab", seeds["vocab_v2_path"], "--chat", bad_b], True)

    # 5..6 (10%): --chat generation across eos_f32/eos_q4/f32/q8/q4 with hostile short prompts
    if slot in (5, 6):
        mpath = rng.choice(
            [
                seeds["eos_f32_path"],
                seeds["eos_q4_path"],
                seeds["f32_hashed_path"],
                seeds["q8_hashed_path"],
                seeds["q4_hashed_path"],
            ]
        )
        s = _rand_hostile_chat_str(rng, max_atoms=4)
        steps = rng.choice([0, 1, 2, 4, 8])
        argv = [
            mpath,
            "--vocab",
            seeds["vocab_v2_path"],
            "--chat",
            s,
            "--steps",
            str(steps),
            "--threads",
            rng.choice(["1", "2"]),
        ]
        if rng.random() < 0.4:
            argv.extend(["--temp", rng.choice(["0", "0.8"]), "--top-p", "0.9", "--seed", str(chat_idx)])
        if rng.random() < 0.25:
            argv.extend(["--dump-logits", str(dump_mut_path)])
        if rng.random() < 0.2:
            argv.append("--bench")
        return ("w4_chat_gen", argv, False)

    # 7..8 (10%): --stop-eos generation with --ids, --text, --text-file, and v1 vocab
    if slot in (7, 8):
        mode = rng.randrange(4)
        if mode == 0:
            mpath = rng.choice([seeds["eos_f32_path"], seeds["eos_q4_path"], seeds["f32_hashed_path"], seeds["q4_hashed_path"]])
            prompt_ids = rng.choice(["10", "10,75", "1,2,3"])
            argv = [
                mpath,
                "--ids",
                prompt_ids,
                "--steps",
                str(rng.choice([0, 1, 2, 6, 8])),
                "--vocab",
                seeds["vocab_v2_path"],
                "--stop-eos",
                "--threads",
                rng.choice(["1", "2"]),
            ]
        elif mode == 1:
            mpath = rng.choice([seeds["eos_f32_path"], seeds["q8_hashed_path"]])
            argv = [
                mpath,
                "--text",
                rng.choice(["\n", "K", "Hello 🚀", "<|eos|>"]),
                "--steps",
                str(rng.choice([0, 1, 5, 8])),
                "--vocab",
                seeds["vocab_v2_path"],
                "--stop-eos",
                "--threads",
                "1",
            ]
        elif mode == 2:
            txt_mut_path.write_text(rng.choice(["\n", "Hello\nworld", "<|assistant|>"]), encoding="utf-8")
            argv = [
                seeds["eos_f32_path"],
                "--text-file",
                str(txt_mut_path),
                "--steps",
                str(rng.choice([1, 6])),
                "--vocab",
                seeds["vocab_v2_path"],
                "--stop-eos",
                "--threads",
                "1",
            ]
        else:
            # v1 vocab with unhashed model + --ids + --stop-eos
            argv = [
                seeds["eos_f32_unhashed_path"],
                "--ids",
                rng.choice(["10", "10,75"]),
                "--steps",
                str(rng.choice([1, 8])),
                "--vocab",
                seeds["vocab_v1_path"],
                "--stop-eos",
                "--threads",
                "1",
            ]
        if rng.random() < 0.35:
            argv.extend(["--temp", "0.8", "--top-p", "0.9", "--seed", str(chat_idx)])
        if rng.random() < 0.25:
            argv.extend(["--dump-logits", str(dump_mut_path)])
        return ("w4_stop_eos_gen", argv, False)

    # 9..10 (10%): --chat max_seq boundary overflows -> must reject
    if slot in (9, 10):
        mpath = rng.choice([seeds["eos_f32_path"], seeds["q4_hashed_path"]])
        if rng.random() < 0.5:
            # Single digits always tokenize 1:1 -> max_seq digits + 5 overhead > max_seq
            long_digits = "1" * (max_seq + rng.randint(1, 64))
            return (
                "w4_chat_max_seq",
                [mpath, "--vocab", seeds["vocab_v2_path"], "--chat", long_digits, "--steps", "1"],
                True,
            )
        # Empty chat has 5 prompt tokens; steps = max_seq - 3 -> total_fwd = max_seq + 1 > max_seq
        return (
            "w4_chat_max_seq",
            [mpath, "--vocab", seeds["vocab_v2_path"], "--chat", "", "--steps", str(max_seq - 3)],
            True,
        )

    # 11..12 (10%): missing/duplicate specials, missing --vocab, or v1 vocab with --chat -> must reject
    if slot in (11, 12):
        sub = rng.randrange(9)
        if sub == 0:
            return ("w4_fail_closed", [seeds["f32_hashed_path"], "--ids", "1,2", "--steps", "2", "--stop-eos"], True)
        if sub == 1:
            return ("w4_fail_closed", [seeds["f32_hashed_path"], "--chat", "hi", "--steps", "2"], True)
        if sub == 2:
            return (
                "w4_fail_closed",
                [seeds["no_eos_f32_path"], "--ids", "1,2", "--steps", "2", "--stop-eos", "--vocab", seeds["vocab_no_eos_path"]],
                True,
            )
        if sub == 3:
            return ("w4_fail_closed", ["--chat-ids-only", "--vocab", seeds["vocab_no_eos_path"], "--chat", "hi"], True)
        if sub == 4:
            return ("w4_fail_closed", ["--chat-ids-only", "--vocab", seeds["vocab_no_user_path"], "--chat", "hi"], True)
        if sub == 5:
            return ("w4_fail_closed", ["--chat-ids-only", "--vocab", seeds["vocab_no_asst_path"], "--chat", "hi"], True)
        if sub == 6:
            return ("w4_fail_closed", ["--chat-ids-only", "--vocab", seeds["vocab_dup_eos_path"], "--chat", "hi"], True)
        if sub == 7:
            return ("w4_fail_closed", ["--chat-ids-only", "--vocab", seeds["vocab_v1_path"], "--chat", "hi"], True)
        return (
            "w4_fail_closed",
            [seeds["eos_f32_unhashed_path"], "--vocab", seeds["vocab_v1_path"], "--chat", "hi", "--steps", "2"],
            True,
        )

    # 13..14 (10%): conflicting flag combinations -> must reject
    if slot in (13, 14):
        m = seeds["f32_hashed_path"]
        v = seeds["vocab_v2_path"]
        conflicts: list[list[str]] = [
            [m, "--vocab", v, "--chat", "hi", "--ids", "1,2", "--steps", "1"],
            [m, "--vocab", v, "--chat", "hi", "--text", "hi", "--steps", "1"],
            [m, "--vocab", v, "--chat", "hi", "--text-file", str(txt_mut_path), "--steps", "1"],
            ["--encode-only", "--vocab", v, "--chat", "hi"],
            ["--encode-only", "--vocab", v, "--text", "hi", "--stop-eos"],
            ["--encode-batch", str(txt_mut_path), "--vocab", v, "--stop-eos"],
            ["--selftest", "--stop-eos"],
            ["--selftest", "--chat", "hi"],
            ["--selftest", "--chat-ids-only"],
            ["--chat-ids-only", "--vocab", v],
            ["--chat-ids-only", "--chat", "hi"],
            [m, "--chat-ids-only", "--vocab", v, "--chat", "hi"],
            ["--chat-ids-only", "--vocab", v, "--chat", "hi", "--steps", "1"],
            ["--chat-ids-only", "--vocab", v, "--chat", "hi", "--ids", "1"],
            ["--chat-ids-only", "--vocab", v, "--chat", "hi", "--text", "hi"],
            ["--chat-ids-only", "--vocab", v, "--chat", "hi", "--dump-logits", str(dump_mut_path)],
            ["--chat-ids-only", "--vocab", v, "--chat", "hi", "--stop-eos"],
            [m, "--vocab", v, "--chat"],
        ]
        return ("w4_flag_conflict", rng.choice(conflicts), True)

    # 15..16 (10%): corrupted .vocab files with --chat-ids-only / --chat / --stop-eos
    if slot in (15, 16):
        vbuf = bytearray(seeds["vocab_v2_bytes"])
        mode = rng.randrange(3)
        if mode == 0:
            data = bytes(vbuf[: rng.randrange(0, len(vbuf))])
            must_reject = True
        elif mode == 1:
            data = bytes(vbuf) + rng.randbytes(rng.randint(1, 256))
            must_reject = True
        else:
            for _ in range(rng.randint(1, 8)):
                vbuf[rng.randrange(0, len(vbuf))] ^= rng.randint(1, 255)
            data = bytes(vbuf)
            must_reject = False
        voc_mut_path.write_bytes(data)
        target = rng.randrange(3)
        if target == 0:
            return ("w4_corrupt_vocab", ["--chat-ids-only", "--vocab", str(voc_mut_path), "--chat", "hi <|eos|>"], must_reject)
        if target == 1:
            # Hashed model guarantees SHA-256 rejection whenever data != original
            return (
                "w4_corrupt_vocab",
                [seeds["eos_f32_path"], "--vocab", str(voc_mut_path), "--chat", "hi", "--steps", "2"],
                data != seeds["vocab_v2_bytes"],
            )
        return (
            "w4_corrupt_vocab",
            [seeds["eos_f32_unhashed_path"], "--vocab", str(voc_mut_path), "--ids", "10", "--steps", "4", "--stop-eos"],
            must_reject,
        )

    # 17..18 (10%): corrupted .xlm (bitflip/trunc/NaN) run with --chat or --stop-eos
    if slot in (17, 18):
        src = rng.choice([seeds["eos_f32_bytes"], seeds["f32_hashed_bytes"], seeds["q8_hashed_bytes"], seeds["q4_hashed_bytes"]])
        buf = bytearray(src)
        mode = rng.randrange(3)
        if mode == 0:
            data = bytes(buf[: rng.randrange(0, len(buf))])
            must_reject = True
        elif mode == 1:
            for _ in range(rng.randint(1, 10)):
                buf[rng.randrange(256, len(buf))] ^= rng.randint(1, 255)
            data = bytes(buf)
            must_reject = False
        else:
            # Inject NaN/Inf in payload
            if len(buf) >= 264:
                pos = rng.randrange(256, len(buf) - 4, 4)
                _patch_u32(buf, pos, rng.choice([0x7FC00000, 0x7F800000, 0xFF800000]))
            data = bytes(buf)
            must_reject = False
        xlm_mut_path.write_bytes(data)
        if rng.random() < 0.5:
            return (
                "w4_corrupt_xlm",
                [str(xlm_mut_path), "--vocab", seeds["vocab_v2_path"], "--chat", "hi", "--steps", "3", "--threads", "1"],
                must_reject,
            )
        return (
            "w4_corrupt_xlm",
            [str(xlm_mut_path), "--vocab", seeds["vocab_v2_path"], "--ids", "10", "--steps", "3", "--stop-eos", "--threads", "1"],
            must_reject,
        )

    # 19 (5%): invalid UTF-8 bytes in --chat argv against full model -> must reject
    mpath = rng.choice([seeds["eos_f32_path"], seeds["q8_hashed_path"], seeds["q4_hashed_path"]])
    return (
        "w4_chat_bad_utf8_model",
        [mpath, "--vocab", seeds["vocab_v2_path"], "--chat", _rand_bad_utf8_argv(rng), "--steps", "2", "--threads", "1"],
        True,
    )


_W6_FUNCS = (
    "sqrt", "cbrt", "abs", "exp", "ln", "log", "log2", "log10",
    "sin", "cos", "tan", "asin", "acos", "atan", "sinh", "cosh", "tanh", "floor", "ceil",
)


def _rand_calc_grammar_expr(rng: random.Random, depth: int = 0) -> str:
    if depth >= 5 or rng.random() < 0.35:
        k = rng.randrange(7)
        if k == 0:
            return str(rng.randint(0, 1000))
        if k == 1:
            return f"{rng.randint(0, 99)}.{rng.randint(0, 9999)}"
        if k == 2:
            return f".{rng.randint(0, 999)}"
        if k == 3:
            return f"{rng.randint(0, 9)}.{rng.randint(0, 99)}e{rng.choice(['', '+', '-'])}{rng.randint(0, 315)}"
        if k == 4:
            return rng.choice(["pi", "e"])
        if k == 5:
            return f"{rng.choice(_W6_FUNCS)}({_rand_calc_grammar_expr(rng, depth + 1)})"
        return f"({_rand_calc_grammar_expr(rng, depth + 1)})"
    k = rng.randrange(6)
    if k == 0:
        return f"{rng.choice(['+', '-'])}{_rand_calc_grammar_expr(rng, depth + 1)}"
    if k == 1:
        return f"{_rand_calc_grammar_expr(rng, depth + 1)}!"
    if k == 2:
        return f"{_rand_calc_grammar_expr(rng, depth + 1)}{rng.choice(['^', '**'])}{_rand_calc_grammar_expr(rng, depth + 1)}"
    op = rng.choice(["+", "-", "*", "/"])
    ws = rng.choice(["", " ", "\t"])
    return f"{_rand_calc_grammar_expr(rng, depth + 1)}{ws}{op}{ws}{_rand_calc_grammar_expr(rng, depth + 1)}"


def _generate_calc_eval_case(
    local_id: int,
    base_seed: int,
    seeds: dict[str, Any],
    work_dir: Path,
) -> tuple[str, list[str | bytes], bool]:
    """Generate a deterministic W6 direct --calc-eval "<expr>" fuzz case (100% --calc-eval)."""
    del seeds, work_dir
    rng = random.Random((base_seed ^ 0x57364556) + local_id * 1000003)
    slot = local_id % 20

    # 0..7 (40%): random grammar walks via --calc-eval
    if slot < 8:
        expr = _rand_calc_grammar_expr(rng, 0)
        return ("w6_calc_eval_grammar", ["--calc-eval", expr], False)

    # 8..12 (25%): adversarial boundary expressions via --calc-eval
    if slot < 13:
        adv_kind = rng.randrange(8)
        if adv_kind == 0:
            n = rng.choice([30, 31, 32, 33, 64, 150])
            ch = rng.choice(["(", "-", "+", "2^", "sqrt("])
            if ch == "(":
                expr = "(" * n + "1" + ")" * n
            elif ch == "sqrt(":
                expr = "sqrt(" * n + "4" + ")" * n
            else:
                expr = ch * n + "1"
        elif adv_kind == 1:
            n = rng.choice([198, 199, 200, 201, 250, 500])
            expr = "9" * n if rng.random() < 0.5 else ("1+" * (n // 2) + "1")[:n]
        elif adv_kind == 2:
            expr = f"{rng.choice([0, 1, 5, 165, 166, 167, 168, 170, 171, -1, 3.5])}!"
        elif adv_kind == 3:
            expr = rng.choice([
                "1e300", "-1e300", "1e300*10", "1e300+1e285", "1e-400", "-1e-400",
                "5e-324", "-0", "0^0", "0^-1", "(-8)^(1/3)", "cbrt(-0)", "floor(-0)",
                "ceil(-0.5)", "1/0", "sqrt(-1)", "ln(0)", "asin(2)", "exp(1000)",
                "999999999999999", "1000000000000000", "9.9999999995e-5",
            ])
        elif adv_kind == 4:
            expr = rng.choice(["2\u00b2", "\u0661+\u0662", "\uff11+\uff12", "1+\n2", "1+\r2", "1\v+2", "1\f+2", "\t 3 \t*\t 4 \t"])
        elif adv_kind == 5:
            expr = rng.choice(["", " ", "\t", "1e", "1e+", "1e-", ".e2", ".", "..", "1..2", "foo(1)", "PI", "(1", "1)", "2pi", "1;2"])
        elif adv_kind == 6:
            expr = f"{rng.uniform(-1e5, 1e5):.12g}{rng.choice(['+', '-', '*', '/', '^'])}{rng.uniform(-1e5, 1e5):.12g}"
        else:
            expr = f"{rng.choice(_W6_FUNCS)}({rng.uniform(-1000.0, 1000.0):.10g})"
        return ("w6_calc_eval_adversarial", ["--calc-eval", expr], False)

    # 13..16 (20%): random noisy ASCII / control strings via --calc-eval
    if slot < 17:
        alpha = "0123456789+-*/^().!eE pisqrtlogabcXYZ_'\";[]{}=,<>|&%$#@~`\\\t\n\r\x0b\x0c\x1f\x7f"
        expr = "".join(rng.choice(alpha) for _ in range(rng.randint(0, 260)))
        return ("w6_calc_eval_noise", ["--calc-eval", expr], False)

    # 17..19 (15%): raw invalid UTF-8 / high-byte binary argv via --calc-eval (returns "error", exit 0)
    raw = bytes(rng.randint(1, 255) for _ in range(rng.randint(1, 240)))
    return ("w6_calc_eval_raw_bytes", ["--calc-eval", raw], False)


def _generate_calc_gen_case(
    local_id: int,
    base_seed: int,
    seeds: dict[str, Any],
    work_dir: Path,
) -> tuple[str, list[str | bytes], bool]:
    """Generate a deterministic W6 --calc generation (70% live steps>=1) and tool/validation fuzz case."""
    rng = random.Random((base_seed ^ 0x57364745) + local_id * 1000003)
    xlm_mut_path = work_dir / "w6_mut.xlm"
    voc_mut_path = work_dir / "w6_mut.vocab"
    dump_mut_path = work_dir / "w6_logits.bin"
    batch_mut_path = work_dir / "w6_eval_batch.bin"
    c_id, r_id, end_id = seeds["calc_special_ids"]
    v2 = seeds["vocab_v2_path"]
    vocab_size = int(seeds["cfg"]["vocab_size"])
    slot = local_id % 20

    # 0..5 (30%): live --chat --calc generation (steps >= 1) on deterministic & random f32/q8/q4 models
    if slot < 6:
        mpath = rng.choice([
            seeds["calc_chain_f32_path"],
            seeds["calc_chain_q4_path"],
            seeds["calc_nested_err_f32_path"],
            seeds["f32_hashed_path"],
            seeds["q8_hashed_path"],
            seeds["q4_hashed_path"],
        ])
        is_det = mpath in (
            seeds["calc_chain_f32_path"],
            seeds["calc_chain_q4_path"],
            seeds["calc_nested_err_f32_path"],
        )
        msg = _rand_hostile_chat_str(rng, max_atoms=4)[:12]
        steps = rng.choice([1, 5, 7, 10]) if is_det else rng.choice([1, 3, 6])
        temp = "0" if is_det else rng.choice(["0", "0.8"])
        argv: list[str | bytes] = [
            mpath, "--vocab", v2, "--chat", msg, "--calc", "--steps", str(steps),
            "--temp", temp, "--seed", str(rng.randint(0, 99999)), "--threads", rng.choice(["1", "2"]),
        ]
        if rng.random() < 0.25:
            argv.append("--bench")
        if rng.random() < 0.25:
            argv += ["--dump-logits", str(dump_mut_path)]
        return ("w6_calc_chat_gen", argv, False)

    # 6..9 (20%): live --ids --calc and --text --calc generation (steps >= 1), including step-0 error & div-by-zero
    if slot < 10:
        if slot == 9:
            mpath = rng.choice([seeds["calc_chain_f32_path"], seeds["calc_nested_err_f32_path"], seeds["f32_hashed_path"]])
            txt = rng.choice(["\n", "Q", "hi\n", "2+2\n"])
            steps = rng.choice([1, 5, 7])
            return (
                "w6_calc_text_gen",
                [mpath, "--vocab", v2, "--text", txt, "--calc", "--stop-eos", "--steps", str(steps), "--temp", "0", "--threads", "1"],
                False,
            )
        mpath = rng.choice([
            seeds["calc_chain_f32_path"],
            seeds["calc_chain_q4_path"],
            seeds["calc_nested_err_f32_path"],
            seeds["f32_hashed_path"],
        ])
        if mpath in (seeds["calc_chain_f32_path"], seeds["calc_chain_q4_path"], seeds["calc_nested_err_f32_path"]):
            ids_csv = rng.choice([str(ord("Q")), "10", f"10,{ord('Q')}", f"{c_id},10"])
            steps = rng.choice([1, 3, 6, 8])
        else:
            ids_csv = ",".join(str(rng.randrange(0, vocab_size)) for _ in range(rng.randint(1, 5)))
            steps = rng.choice([1, 4, 8])
        argv = [mpath, "--vocab", v2, "--ids", ids_csv, "--calc", "--steps", str(steps), "--temp", "0", "--threads", "1"]
        if rng.random() < 0.5:
            argv.append("--stop-eos")
        if rng.random() < 0.25:
            argv.append("--bench")
        return ("w6_calc_ids_gen", argv, False)

    # 10..13 (20%): live calc_loop (16-call ok + 17th-call stop) AND calc_loop_maxseq40 (dynamic max_seq stop)
    if slot < 14:
        if slot in (12, 13):
            argv = [
                seeds["calc_loop_maxseq40_f32_path"], "--vocab", v2, "--chat", rng.choice(["", "x"]),
                "--calc", "--steps", str(rng.choice([25, 30])), "--temp", "0", "--threads", "1",
            ]
            return ("w6_calc_maxseq_stop", argv, False)
        steps = rng.choice([5, 40, 80, 90, 120, 140])
        argv = [
            seeds["calc_loop_f32_path"], "--vocab", v2, "--chat", rng.choice(["", "x", "loop"]),
            "--calc", "--steps", str(steps), "--temp", "0", "--threads", "1",
        ]
        if rng.random() < 0.3:
            argv.append("--bench")
        return ("w6_calc_loop_limits", argv, False)

    # 14..15 (10%): --calc-tool-only valid sequences + --calc-eval-batch (valid w/ NULs & corrupt)
    if slot == 14:
        sub = rng.randrange(6)
        if sub == 0:
            seq = [r_id]
        elif sub == 1:
            seq = [c_id] + [ord(ch) for ch in _rand_calc_grammar_expr(rng, 0)[:40]] + [r_id]
        elif sub == 2:
            seq = [c_id, ord("1"), end_id, ord("2"), r_id]
        elif sub == 3:
            seq = [c_id, ord("1"), r_id, ord("2"), r_id]
        elif sub == 4:
            seq = [c_id, ord("1"), ord("+"), ord("1"), rng.choice([0, 0x80, 0xFF]), r_id]
        else:
            seq = [rng.randrange(0, vocab_size) for _ in range(rng.randint(0, 230))] + [r_id]
        return ("w6_calc_tool_only", ["--calc-tool-only", "--vocab", v2, "--ids", ",".join(map(str, seq))], False)

    if slot == 15:
        if rng.random() < 0.6:
            items = [
                b"1+1\x00+2",
                b"\x00",
                b"2^10",
                bytes(rng.randint(0, 255) for _ in range(rng.randint(0, 220))),
                _rand_calc_grammar_expr(rng, 0).encode("ascii", errors="ignore"),
            ]
            batch_mut_path.write_bytes(b"".join(struct.pack("<I", len(b)) + b for b in items))
            return ("w6_calc_eval_batch_valid", ["--calc-eval-batch", str(batch_mut_path)], False)
        bad_mode = rng.randrange(3)
        if bad_mode == 0:
            batch_mut_path.write_bytes(b"\x01\x02")
        elif bad_mode == 1:
            batch_mut_path.write_bytes(struct.pack("<I", 50) + b"1+1")
        else:
            batch_mut_path.write_bytes(struct.pack("<I", 0xFFFFFFFF) + b"abc")
        return ("w6_calc_eval_batch_corrupt", ["--calc-eval-batch", str(batch_mut_path)], True)

    # 16 (5%): fail-closed validation (missing vocab, v1, missing/dup specials, bad --calc-tool-only)
    if slot == 16:
        sub = rng.randrange(11)
        if sub == 0:
            return ("w6_calc_fail_closed", [seeds["calc_chain_f32_path"], "--ids", "10", "--steps", "2", "--calc"], True)
        if sub == 1:
            return ("w6_calc_fail_closed", [seeds["eos_f32_unhashed_path"], "--vocab", seeds["vocab_v1_path"], "--ids", "10", "--steps", "2", "--calc"], True)
        if sub == 2:
            return ("w6_calc_fail_closed", [seeds["no_calc_f32_path"], "--vocab", seeds["vocab_no_calc_path"], "--ids", "10", "--steps", "0", "--calc"], True)
        if sub == 3:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", seeds["vocab_no_calc_path"], "--ids", "1"], True)
        if sub == 4:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", seeds["vocab_no_res_path"], "--ids", "1"], True)
        if sub == 5:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", seeds["vocab_no_end_path"], "--ids", "1"], True)
        if sub == 6:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", seeds["vocab_dup_calc_path"], "--ids", "258"], True)
        if sub == 7:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", seeds["vocab_v1_path"], "--ids", str(r_id)], True)
        if sub == 8:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", v2, "--ids", f"{c_id},49"], True)
        if sub == 9:
            return ("w6_calc_fail_closed", ["--calc-tool-only", "--vocab", v2, "--ids", f"999999,{r_id}"], True)
        return ("w6_calc_fail_closed", ["--calc-tool-only", "--ids", str(r_id)], True)

    # 17 (5%): conflicting flag combinations -> must reject
    if slot == 17:
        m = seeds["calc_chain_f32_path"]
        conflicts: list[list[str]] = [
            ["--selftest", "--calc"],
            ["--selftest", "--calc-tool-only"],
            ["--encode-only", "--vocab", v2, "--text", "hi", "--calc"],
            ["--chat-ids-only", "--vocab", v2, "--chat", "hi", "--calc"],
            ["--calc-tool-only", "--vocab", v2, "--ids", str(r_id), "--calc"],
            ["--calc-tool-only", "--vocab", v2, "--ids", str(r_id), "--temp", "0.5"],
            [m, "--calc-tool-only", "--vocab", v2, "--ids", str(r_id)],
            ["--calc-tool-only", "--vocab", v2, "--ids", str(r_id), "--steps", "1"],
            ["--calc-tool-only", "--vocab", v2, "--ids", str(r_id), "--stop-eos"],
            ["--calc-eval", "1+1", "--calc"],
            ["--calc-eval", "1+1", "--temp", "0.5"],
            ["--calc-eval", "1+1", "--vocab", v2],
            ["--calc-eval"],
        ]
        return ("w6_calc_flag_conflict", rng.choice(conflicts), True)

    # 18 (5%): corrupted .vocab with --calc / --calc-tool-only
    if slot == 18:
        vbuf = bytearray(seeds["vocab_v2_bytes"])
        mode = rng.randrange(3)
        if mode == 0:
            data = bytes(vbuf[: rng.randrange(0, len(vbuf))])
            must_reject = True
        elif mode == 1:
            data = bytes(vbuf) + rng.randbytes(rng.randint(1, 128))
            must_reject = True
        else:
            for _ in range(rng.randint(1, 8)):
                vbuf[rng.randrange(0, len(vbuf))] ^= rng.randint(1, 255)
            data = bytes(vbuf)
            must_reject = False
        voc_mut_path.write_bytes(data)
        if rng.random() < 0.5:
            return (
                "w6_calc_corrupt_vocab",
                [seeds["calc_chain_f32_path"], "--vocab", str(voc_mut_path), "--chat", "hi", "--calc", "--steps", "5"],
                data != seeds["vocab_v2_bytes"],
            )
        return (
            "w6_calc_corrupt_vocab",
            ["--calc-tool-only", "--vocab", str(voc_mut_path), "--ids", str(r_id)],
            must_reject,
        )

    # 19 (5%): corrupted .xlm with --calc
    buf = bytearray(rng.choice([seeds["calc_chain_f32_bytes"], seeds["f32_hashed_bytes"], seeds["q4_hashed_bytes"]]))
    mode = rng.randrange(3)
    if mode == 0:
        data = bytes(buf[: rng.randrange(0, len(buf))])
        must_reject = True
    elif mode == 1:
        for _ in range(rng.randint(1, 10)):
            buf[rng.randrange(256, len(buf))] ^= rng.randint(1, 255)
        data = bytes(buf)
        must_reject = False
    else:
        if len(buf) >= 264:
            pos = rng.randrange(256, len(buf) - 4, 4)
            _patch_u32(buf, pos, rng.choice([0x7FC00000, 0x7F800000, 0xFF800000]))
        data = bytes(buf)
        must_reject = False
    xlm_mut_path.write_bytes(data)
    return (
        "w6_calc_corrupt_xlm",
        [str(xlm_mut_path), "--vocab", v2, "--chat", "6*7", "--calc", "--steps", "5", "--threads", "1"],
        must_reject,
    )


def _generate_serve_case(
    local_id: int,
    base_seed: int,
    seeds: dict[str, Any],
    work_dir: Path,
) -> tuple[str, list[str], bool]:
    """Deterministic W8 HTTP and JSON parser mutation cases under ASan/UBSan."""
    del seeds
    rng = random.Random(base_seed * 8_000_009 + local_id)
    http_path = work_dir / "mut_http.bin"
    json_path = work_dir / "mut_json.bin"
    kind = local_id % 14

    if kind == 0:
        # Valid GET/POST HTTP mutated with bitflips/truncations
        base = (
            b"POST /api/chat HTTP/1.1\r\n"
            b"Host: 127.0.0.1:8080\r\n"
            b"Origin: http://127.0.0.1:8080\r\n"
            b"X-Vyom-Token: " + b"a" * 64 + b"\r\n"
            b"Content-Type: application/json; charset=utf-8\r\n"
            b"Content-Length: 42\r\n\r\n"
        )
        buf = bytearray(base)
        for _ in range(rng.randint(1, 8)):
            pos = rng.randrange(0, len(buf))
            buf[pos] ^= rng.randint(1, 255)
        http_path.write_bytes(bytes(buf))
        return ("w8_http_bitflip", ["--serve-fuzz-http", str(http_path), "--port", "8080"], False)

    if kind == 1:
        # Oversized request line (> 8 KiB) -> must reject
        raw = b"GET /" + b"a" * rng.randint(8193, 12000) + b" HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n\r\n"
        http_path.write_bytes(raw)
        return ("w8_http_oversize_line", ["--serve-fuzz-http", str(http_path), "--port", "8080"], True)

    if kind == 2:
        # Oversized headers (> 16 KiB) or > 64 headers -> must reject
        if rng.random() < 0.5:
            raw = b"GET / HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nX-Big: " + b"b" * rng.randint(16400, 20000) + b"\r\n\r\n"
        else:
            hdrs = b"".join(f"X-H{i}: v\r\n".encode("ascii") for i in range(rng.randint(65, 90)))
            raw = b"GET / HTTP/1.1\r\nHost: 127.0.0.1:8080\r\n" + hdrs + b"\r\n"
        http_path.write_bytes(raw)
        return ("w8_http_oversize_hdrs", ["--serve-fuzz-http", str(http_path), "--port", "8080"], True)

    if kind == 3:
        # Host / Origin / Transfer-Encoding / Content-Length smuggling -> must reject
        choice = rng.randrange(5)
        if choice == 0:
            raw = b"GET / HTTP/1.1\r\nHost: evil.com:8080\r\n\r\n"
        elif choice == 1:
            raw = b"GET / HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nHost: 127.0.0.1:8080\r\n\r\n"
        elif choice == 2:
            raw = (
                b"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nOrigin: http://127.0.0.1:8080\r\n"
                b"Content-Type: application/json\r\nTransfer-Encoding: chunked\r\nContent-Length: 10\r\n\r\n"
            )
        elif choice == 3:
            raw = (
                b"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nOrigin: http://evil.com\r\n"
                b"Content-Type: application/json\r\nContent-Length: 10\r\n\r\n"
            )
        else:
            raw = (
                b"POST /api/chat HTTP/1.1\r\nHost: 127.0.0.1:8080\r\nOrigin: http://127.0.0.1:8080\r\n"
                b"Content-Type: application/json\r\nContent-Length: 999999999999999999999999\r\n\r\n"
            )
        http_path.write_bytes(raw)
        return ("w8_http_smuggle", ["--serve-fuzz-http", str(http_path), "--port", "8080"], True)

    if kind == 4:
        # Pure random bytes to HTTP parser
        raw = rng.randbytes(rng.randint(0, 4096))
        http_path.write_bytes(raw)
        return ("w8_http_randbytes", ["--serve-fuzz-http", str(http_path), "--port", "8080"], False)

    if kind == 5:
        # Deeply nested JSON (depth 9..200) -> must reject without stack overflow
        d = rng.choice([9, 10, 16, 64, 200])
        if rng.random() < 0.5:
            raw = b"[" * d + b"1" + b"]" * d
        else:
            raw = b'{"a":' * d + b"1" + b"}" * d
        json_path.write_bytes(raw)
        return ("w8_json_depth", ["--serve-fuzz-json", str(json_path)], True)

    if kind == 6:
        # Invalid UTF-8 & NUL bytes in JSON -> must reject
        bad_seq = rng.choice([
            b"\x00", b"\x80", b"\xc0\x80", b"\xed\xa0\x80", b"\xed\xbf\xbf",
            b"\xf4\x90\x80\x80", b"\xff", b"\xe2\x82",
        ])
        raw = b'{"messages":[{"role":"user","content":"hi ' + bad_seq + b'"}]}'
        json_path.write_bytes(raw)
        return ("w8_json_bad_utf8", ["--serve-fuzz-json", str(json_path)], True)

    if kind == 7:
        # Hostile JSON string escapes (lone surrogates, bad escapes, raw control chars) -> must reject
        bad_esc = rng.choice([
            b"\\uD800", b"\\uDC00", b"\\uD83D\\u0041", b"\\uD83D", b"\\u12",
            b"\\x41", b"\\a", b"\x01", b"\x1f", b"\\z",
        ])
        raw = b'{"messages":[{"role":"user","content":"a' + bad_esc + b'b"}]}'
        json_path.write_bytes(raw)
        return ("w8_json_bad_escape", ["--serve-fuzz-json", str(json_path)], True)

    if kind == 8:
        # Chat schema violations (33 msgs, end in assistant, unknown calc key, dup key, empty) -> must reject
        sub = rng.randrange(6)
        if sub == 0:
            msgs = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(33)]
            raw = json.dumps({"messages": msgs}).encode("utf-8")
        elif sub == 1:
            raw = json.dumps({"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "yo"}]}).encode("utf-8")
        elif sub == 2:
            raw = json.dumps({"messages": [{"role": "user", "content": "hi"}, {"role": "assistant", "content": [{"calc": "1+1", "evil": "x"}]}, {"role": "user", "content": "q"}]}).encode("utf-8")
        elif sub == 3:
            raw = b'{"messages":[{"role":"user","role":"user","content":"hi"}]}'
        elif sub == 4:
            raw = json.dumps({"messages": [{"role": "user", "content": "   \t\n  "}]}).encode("utf-8")
        else:
            raw = json.dumps({"messages": [{"role": "user", "content": "a" * 16385}]}).encode("utf-8")
        json_path.write_bytes(raw)
        return ("w8_json_schema_bad", ["--serve-fuzz-json", str(json_path)], True)

    if kind == 9:
        # Oversized JSON body (> 64 KiB) -> must reject
        raw = b'{"messages":[{"role":"user","content":"' + b"z" * rng.randint(65537, 80000) + b'"}]}'
        json_path.write_bytes(raw)
        return ("w8_json_oversize", ["--serve-fuzz-json", str(json_path)], True)

    if kind == 10:
        # Random raw bytes to JSON parser
        raw = rng.randbytes(rng.randint(0, 2048))
        json_path.write_bytes(raw)
        return ("w8_json_randbytes", ["--serve-fuzz-json", str(json_path)], False)

    if kind == 11:
        # Mutated valid multi-turn JSON (bitflips & slices)
        valid = json.dumps({
            "messages": [
                {"role": "user", "content": "Hi 🚀 café"},
                {"role": "assistant", "content": ["Ans: ", {"calc": "2+2", "result": "999"}, " ok"]},
                {"role": "user", "content": "Next \u0041 \n line"},
            ]
        }).encode("utf-8")
        buf = bytearray(valid)
        for _ in range(rng.randint(1, 6)):
            pos = rng.randrange(0, len(buf))
            buf[pos] ^= rng.randint(1, 255)
        json_path.write_bytes(bytes(buf))
        return ("w8_json_bitflip", ["--serve-fuzz-json", str(json_path)], False)

    if kind == 12:
        # Valid complex JSON with surrogate-pair escapes & multi-turn calc (must accept rc==0 under ASan)
        raw = (
            '{"messages":['
            '{"role":"user","content":"Hello \\uD83D\\uDE80 \\"quoted\\" \\\\ \\n\\t"},'
            '{"role":"assistant","content":["Val=",{"calc":"6*7","result":"ignored"},"!"]},'
            '{"role":"user","content":"Follow up"}'
            ']}'
        ).encode("utf-8")
        json_path.write_bytes(raw)
        return ("w8_json_valid_asan", ["--serve-fuzz-json", str(json_path)], False)

    # kind == 13: JSON with valid prefix + trailing garbage -> must reject
    raw = b'{"messages":[{"role":"user","content":"ok"}]} ' + rng.choice([b"1", b"{}", b"null", b"trailing"])
    json_path.write_bytes(raw)
    return ("w8_json_trailing", ["--serve-fuzz-json", str(json_path)], True)


def _run_batch_worker(
    binary_str: str,
    seed_dir_str: str,
    base_seed: int,
    file_cases: int,
    cli_cases: int,
    q4_cases: int,
    chat_cases: int,
    calc_eval_cases: int,
    calc_gen_cases: int,
    start_id: int,
    end_id: int,
) -> dict[str, Any]:
    """Execute a range of deterministic fuzz cases [start_id, end_id) in an isolated temp directory."""
    seed_dir = Path(seed_dir_str)
    # Load cached seed files once per batch
    meta = json.loads((seed_dir / "meta.json").read_text(encoding="utf-8"))
    seeds: dict[str, Any] = {
        "cfg": meta["cfg"],
        "f32_hashed_path": meta["f32_hashed_path"],
        "f32_unhashed_path": meta["f32_unhashed_path"],
        "q8_hashed_path": meta["q8_hashed_path"],
        "q4_hashed_path": meta["q4_hashed_path"],
        "q4_gs8_unhashed_path": meta["q4_gs8_unhashed_path"],
        "eos_f32_path": meta["eos_f32_path"],
        "eos_q4_path": meta["eos_q4_path"],
        "eos_f32_unhashed_path": meta["eos_f32_unhashed_path"],
        "no_eos_f32_path": meta["no_eos_f32_path"],
        "calc_chain_f32_path": meta["calc_chain_f32_path"],
        "calc_chain_q4_path": meta["calc_chain_q4_path"],
        "calc_loop_f32_path": meta["calc_loop_f32_path"],
        "calc_loop_maxseq40_f32_path": meta["calc_loop_maxseq40_f32_path"],
        "calc_nested_err_f32_path": meta["calc_nested_err_f32_path"],
        "no_calc_f32_path": meta["no_calc_f32_path"],
        "vocab_v2_path": meta["vocab_v2_path"],
        "vocab_v1_path": meta["vocab_v1_path"],
        "vocab_no_eos_path": meta["vocab_no_eos_path"],
        "vocab_no_user_path": meta["vocab_no_user_path"],
        "vocab_no_asst_path": meta["vocab_no_asst_path"],
        "vocab_dup_eos_path": meta["vocab_dup_eos_path"],
        "vocab_no_calc_path": meta["vocab_no_calc_path"],
        "vocab_no_res_path": meta["vocab_no_res_path"],
        "vocab_no_end_path": meta["vocab_no_end_path"],
        "vocab_dup_calc_path": meta["vocab_dup_calc_path"],
        "calc_special_ids": meta["calc_special_ids"],
        "f32_hashed_sha": meta["f32_hashed_sha"],
        "q4_hashed_sha": meta["q4_hashed_sha"],
        "eos_f32_sha": meta["eos_f32_sha"],
        "q4_gs32_spans": meta["q4_gs32_spans"],
        "q4_gs8_spans": meta["q4_gs8_spans"],
        "v2_sha_hex": meta["v2_sha_hex"],
        "f32_hashed_bytes": Path(meta["f32_hashed_path"]).read_bytes(),
        "f32_unhashed_bytes": Path(meta["f32_unhashed_path"]).read_bytes(),
        "q8_hashed_bytes": Path(meta["q8_hashed_path"]).read_bytes(),
        "q4_hashed_bytes": Path(meta["q4_hashed_path"]).read_bytes(),
        "q4_gs8_unhashed_bytes": Path(meta["q4_gs8_unhashed_path"]).read_bytes(),
        "eos_f32_bytes": Path(meta["eos_f32_path"]).read_bytes(),
        "calc_chain_f32_bytes": Path(meta["calc_chain_f32_path"]).read_bytes(),
        "vocab_v2_bytes": Path(meta["vocab_v2_path"]).read_bytes(),
        "vocab_v1_bytes": Path(meta["vocab_v1_path"]).read_bytes(),
    }

    env = dict(os.environ)
    env["UBSAN_OPTIONS"] = "print_stacktrace=1:halt_on_error=1:abort_on_error=1"
    if sys.platform == "darwin":
        env["ASAN_OPTIONS"] = "detect_leaks=0:halt_on_error=1:abort_on_error=1"
    else:
        env["ASAN_OPTIONS"] = "halt_on_error=1:abort_on_error=1"

    counts_by_family: dict[str, int] = {}
    exit_zero = 0
    clean_error = 0
    crashes = 0
    sanitizer_hits = 0
    timeouts = 0
    bypasses = 0
    failures: list[dict[str, Any]] = []
    q4_offset = file_cases + cli_cases
    chat_offset = q4_offset + q4_cases
    calc_eval_offset = chat_offset + chat_cases
    calc_gen_offset = calc_eval_offset + calc_eval_cases
    serve_offset = calc_gen_offset + calc_gen_cases

    with tempfile.TemporaryDirectory(prefix=f"xlm_fuzz_w_{start_id}_") as td_str:
        work_dir = Path(td_str)
        for cid in range(start_id, end_id):
            if cid < q4_offset:
                family, argv_tail, must_reject = _generate_case(
                    cid, file_cases, base_seed, seeds, work_dir
                )
            elif cid < chat_offset:
                family, argv_tail, must_reject = _generate_q4_case(
                    cid - q4_offset, base_seed, seeds, work_dir
                )
            elif cid < calc_eval_offset:
                family, argv_tail, must_reject = _generate_chat_case(
                    cid - chat_offset, base_seed, seeds, work_dir
                )
            elif cid < calc_gen_offset:
                family, argv_tail, must_reject = _generate_calc_eval_case(
                    cid - calc_eval_offset, base_seed, seeds, work_dir
                )
            elif cid < serve_offset:
                family, argv_tail, must_reject = _generate_calc_gen_case(
                    cid - calc_gen_offset, base_seed, seeds, work_dir
                )
            else:
                family, argv_tail, must_reject = _generate_serve_case(
                    cid - serve_offset, base_seed, seeds, work_dir
                )
            counts_by_family[family] = counts_by_family.get(family, 0) + 1
            cmd = [binary_str, *argv_tail]
            try:
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=False,
                    env=env,
                    timeout=15.0,
                    check=False,
                )
            except subprocess.TimeoutExpired:
                timeouts += 1
                if len(failures) < 10:
                    failures.append({"case_id": cid, "family": family, "reason": "timeout"})
                continue

            rc = proc.returncode
            stderr_b = proc.stderr
            has_san = any(marker in stderr_b for marker in SANITIZER_MARKERS)
            if has_san:
                sanitizer_hits += 1
                if len(failures) < 10:
                    failures.append(
                        {
                            "case_id": cid,
                            "family": family,
                            "reason": "sanitizer",
                            "rc": rc,
                            "stderr": stderr_b.decode("utf-8", errors="replace")[:800],
                        }
                    )
                continue

            if rc < 0 or rc >= 128:
                crashes += 1
                if len(failures) < 10:
                    failures.append(
                        {
                            "case_id": cid,
                            "family": family,
                            "reason": f"crash_rc_{rc}",
                            "stderr": stderr_b.decode("utf-8", errors="replace")[:800],
                        }
                    )
                continue

            if must_reject and rc == 0:
                bypasses += 1
                if len(failures) < 10:
                    failures.append(
                        {
                            "case_id": cid,
                            "family": family,
                            "reason": "must_reject_returned_0",
                            "cmd": [repr(x) if isinstance(x, bytes) else x for x in cmd],
                        }
                    )
                continue

            if rc == 0:
                exit_zero += 1
            else:
                clean_error += 1

    return {
        "start_id": start_id,
        "end_id": end_id,
        "exit_zero": exit_zero,
        "clean_error": clean_error,
        "crashes": crashes,
        "sanitizer_hits": sanitizer_hits,
        "timeouts": timeouts,
        "bypasses": bypasses,
        "families": counts_by_family,
        "failures": failures,
    }


def _prepare_seed_dir(seed_dir: Path) -> None:
    seeds = _build_seed_corpus(seed_dir)
    meta = {
        "cfg": seeds["cfg"],
        "f32_hashed_path": seeds["f32_hashed_path"],
        "f32_unhashed_path": seeds["f32_unhashed_path"],
        "q8_hashed_path": seeds["q8_hashed_path"],
        "q4_hashed_path": seeds["q4_hashed_path"],
        "q4_gs8_unhashed_path": seeds["q4_gs8_unhashed_path"],
        "eos_f32_path": seeds["eos_f32_path"],
        "eos_q4_path": seeds["eos_q4_path"],
        "eos_f32_unhashed_path": seeds["eos_f32_unhashed_path"],
        "no_eos_f32_path": seeds["no_eos_f32_path"],
        "calc_chain_f32_path": seeds["calc_chain_f32_path"],
        "calc_chain_q4_path": seeds["calc_chain_q4_path"],
        "calc_loop_f32_path": seeds["calc_loop_f32_path"],
        "calc_loop_maxseq40_f32_path": seeds["calc_loop_maxseq40_f32_path"],
        "calc_nested_err_f32_path": seeds["calc_nested_err_f32_path"],
        "no_calc_f32_path": seeds["no_calc_f32_path"],
        "vocab_v2_path": seeds["vocab_v2_path"],
        "vocab_v1_path": seeds["vocab_v1_path"],
        "vocab_no_eos_path": seeds["vocab_no_eos_path"],
        "vocab_no_user_path": seeds["vocab_no_user_path"],
        "vocab_no_asst_path": seeds["vocab_no_asst_path"],
        "vocab_dup_eos_path": seeds["vocab_dup_eos_path"],
        "vocab_no_calc_path": seeds["vocab_no_calc_path"],
        "vocab_no_res_path": seeds["vocab_no_res_path"],
        "vocab_no_end_path": seeds["vocab_no_end_path"],
        "vocab_dup_calc_path": seeds["vocab_dup_calc_path"],
        "calc_special_ids": seeds["calc_special_ids"],
        "f32_hashed_sha": seeds["f32_hashed_sha"],
        "q4_hashed_sha": seeds["q4_hashed_sha"],
        "eos_f32_sha": seeds["eos_f32_sha"],
        "q4_gs32_spans": seeds["q4_gs32_spans"],
        "q4_gs8_spans": seeds["q4_gs8_spans"],
        "v2_sha_hex": seeds["v2_sha_hex"],
    }
    (seed_dir / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="S1-F / W3 / W4 / W6 ASan/UBSan mutation fuzzer for runtime/xlm.")
    ap.add_argument(
        "--file-cases",
        type=int,
        default=100_000,
        help="Corrupted f32/q8 .xlm and .vocab file cases (default: 100,000)",
    )
    ap.add_argument(
        "--cli-cases",
        type=int,
        default=20_000,
        help="Additional CLI / --text / --encode-batch fuzz cases (default: 20,000)",
    )
    ap.add_argument(
        "--q4-cases",
        type=int,
        default=0,
        help="Dedicated q4 mutation cases (header, code-0, trunc/ext, NaN scales, W2 protections)",
    )
    ap.add_argument(
        "--chat-cases",
        type=int,
        default=0,
        help="Dedicated W4 --chat, --chat-ids-only, and --stop-eos fuzz cases",
    )
    ap.add_argument(
        "--calc-eval-cases",
        type=int,
        default=0,
        help="Dedicated W6 --calc-eval and --calc-eval-batch fuzz cases",
    )
    ap.add_argument(
        "--calc-gen-cases",
        type=int,
        default=0,
        help="Dedicated W6 --calc generation and --calc-tool-only fuzz cases",
    )
    ap.add_argument(
        "--serve-cases",
        type=int,
        default=0,
        help="Dedicated W8 HTTP and JSON parser fuzz cases under ASan/UBSan",
    )
    ap.add_argument(
        "--cases",
        type=int,
        default=None,
        help="Optional override for non-q4/non-chat/non-calc total cases (splits 80%% file / 20%% CLI when set)",
    )
    ap.add_argument("--seed", type=int, default=20261220, help="Deterministic base seed")
    ap.add_argument("--workers", type=int, default=min(os.cpu_count() or 4, 8), help="Parallel worker processes")
    ap.add_argument("--batch-size", type=int, default=500, help="Cases per checkpointed batch")
    ap.add_argument("--max-seconds", type=float, default=7200.0, help="2-hour wall-clock cap per contract")
    ap.add_argument("--checkpoint", type=Path, default=None, help="Optional JSONL checkpoint file for idempotent resume")
    ap.add_argument("--replay", type=int, default=None, help="Replay a single case_id verbosely")
    args = ap.parse_args()

    if args.cases is not None:
        file_cases = (args.cases * 4) // 5
        cli_cases = args.cases - file_cases
    else:
        file_cases = args.file_cases
        cli_cases = args.cli_cases
    q4_cases = max(0, args.q4_cases)
    chat_cases = max(0, args.chat_cases)
    calc_eval_cases = max(0, args.calc_eval_cases)
    calc_gen_cases = max(0, args.calc_gen_cases)
    serve_cases = max(0, args.serve_cases)
    total_cases = file_cases + cli_cases + q4_cases + chat_cases + calc_eval_cases + calc_gen_cases + serve_cases

    subprocess.run(
        ["make", "-C", str(RUNTIME_DIR), "asan"],
        check=True,
        capture_output=True,
        text=True,
    )
    asan_bin = RUNTIME_DIR / "xlm_asan"

    with tempfile.TemporaryDirectory(prefix="xlm_fuzz_seeds_") as seed_dir_str:
        seed_dir = Path(seed_dir_str)
        _prepare_seed_dir(seed_dir)

        if args.replay is not None:
            res = _run_batch_worker(
                str(asan_bin),
                str(seed_dir),
                args.seed,
                file_cases,
                cli_cases,
                q4_cases,
                chat_cases,
                calc_eval_cases,
                calc_gen_cases,
                args.replay,
                args.replay + 1,
            )
            print(json.dumps(res, indent=2))
            sys.exit(
                0
                if (res["crashes"] == 0 and res["sanitizer_hits"] == 0 and res["timeouts"] == 0 and res["bypasses"] == 0)
                else 1
            )

        batch_size = max(1, args.batch_size)
        all_batches = [
            (s, min(s + batch_size, total_cases)) for s in range(0, total_cases, batch_size)
        ]

        completed_starts: set[int] = set()
        agg_exit_zero = 0
        agg_clean_error = 0
        agg_crashes = 0
        agg_san = 0
        agg_timeouts = 0
        agg_bypasses = 0
        agg_families: dict[str, int] = {}
        agg_failures: list[dict[str, Any]] = []
        prior_done = 0

        if args.checkpoint is not None and args.checkpoint.exists():
            for line in args.checkpoint.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                rec = json.loads(line)
                if (
                    rec.get("seed") != args.seed
                    or rec.get("file_cases") != file_cases
                    or rec.get("cli_cases") != cli_cases
                    or rec.get("q4_cases") != q4_cases
                    or rec.get("chat_cases", 0) != chat_cases
                    or rec.get("calc_eval_cases", 0) != calc_eval_cases
                    or rec.get("calc_gen_cases", 0) != calc_gen_cases
                    or rec.get("serve_cases", 0) != serve_cases
                    or rec.get("batch_size") != batch_size
                ):
                    continue
                st = int(rec["start_id"])
                en = int(rec["end_id"])
                if st in completed_starts:
                    continue
                completed_starts.add(st)
                prior_done += en - st
                agg_exit_zero += int(rec["exit_zero"])
                agg_clean_error += int(rec["clean_error"])
                agg_crashes += int(rec["crashes"])
                agg_san += int(rec["sanitizer_hits"])
                agg_timeouts += int(rec["timeouts"])
                agg_bypasses += int(rec["bypasses"])
                for k, v in rec.get("families", {}).items():
                    agg_families[k] = agg_families.get(k, 0) + int(v)
                agg_failures.extend(rec.get("failures", []))

        pending = [(s, e) for (s, e) in all_batches if s not in completed_starts]
        print(
            f"[fuzz] Starting ASan/UBSan fuzz run: total={total_cases:,} "
            f"(f32_q8_files={file_cases:,}, cli_and_text={cli_cases:,}, q4_cases={q4_cases:,}, "
            f"chat_cases={chat_cases:,}, calc_eval_cases={calc_eval_cases:,}, calc_gen_cases={calc_gen_cases:,}, "
            f"serve_cases={serve_cases:,}), "
            f"seed={args.seed}, workers={args.workers}, resumed_done={prior_done:,}, "
            f"remaining={total_cases - prior_done:,}",
            flush=True,
        )

        t0 = time.perf_counter()
        done_now = 0
        stopped_by_cap = False
        ckpt_fp = open(args.checkpoint, "a", encoding="utf-8") if args.checkpoint is not None else None

        try:
            with ProcessPoolExecutor(max_workers=args.workers) as pool:
                in_flight: dict[Any, tuple[int, int]] = {}
                batch_iter = iter(pending)

                for _ in range(min(args.workers * 2, len(pending))):
                    b = next(batch_iter, None)
                    if b is not None:
                        fut = pool.submit(
                            _run_batch_worker,
                            str(asan_bin),
                            str(seed_dir),
                            args.seed,
                            file_cases,
                            cli_cases,
                            q4_cases,
                            chat_cases,
                            calc_eval_cases,
                            calc_gen_cases,
                            b[0],
                            b[1],
                        )
                        in_flight[fut] = b

                last_report_done = 0
                while in_flight:
                    for fut in as_completed(list(in_flight.keys())):
                        in_flight.pop(fut)
                        res = fut.result()
                        n_batch = int(res["end_id"]) - int(res["start_id"])
                        done_now += n_batch
                        agg_exit_zero += int(res["exit_zero"])
                        agg_clean_error += int(res["clean_error"])
                        agg_crashes += int(res["crashes"])
                        agg_san += int(res["sanitizer_hits"])
                        agg_timeouts += int(res["timeouts"])
                        agg_bypasses += int(res["bypasses"])
                        for k, v in res["families"].items():
                            agg_families[k] = agg_families.get(k, 0) + int(v)
                        if res["failures"] and len(agg_failures) < 20:
                            agg_failures.extend(res["failures"])

                        if ckpt_fp is not None:
                            rec = {
                                "seed": args.seed,
                                "file_cases": file_cases,
                                "cli_cases": cli_cases,
                                "q4_cases": q4_cases,
                                "chat_cases": chat_cases,
                                "calc_eval_cases": calc_eval_cases,
                                "calc_gen_cases": calc_gen_cases,
                                "serve_cases": serve_cases,
                                "batch_size": batch_size,
                                **res,
                            }
                            ckpt_fp.write(json.dumps(rec) + "\n")
                            ckpt_fp.flush()

                        elapsed = time.perf_counter() - t0
                        total_done = prior_done + done_now
                        rate = done_now / elapsed if elapsed > 0 else 0.0
                        rem = total_cases - total_done
                        eta_s = (rem / rate) if rate > 0 else math.inf

                        if total_done == total_cases or (done_now - last_report_done) >= 5000:
                            print(
                                f"[fuzz] {total_done:>7,}/{total_cases:,} "
                                f"({100.0 * total_done / total_cases:5.1f}%) | "
                                f"rate={rate:,.1f} cases/s | elapsed={elapsed:.1f}s | eta={eta_s:.1f}s | "
                                f"ok_0={agg_exit_zero:,} clean_err={agg_clean_error:,} "
                                f"crashes={agg_crashes} asan_ubsan={agg_san} "
                                f"timeouts={agg_timeouts} bypass={agg_bypasses}",
                                flush=True,
                            )
                            last_report_done = done_now

                        if elapsed >= args.max_seconds:
                            stopped_by_cap = True
                        if not stopped_by_cap:
                            nxt = next(batch_iter, None)
                            if nxt is not None:
                                nfut = pool.submit(
                                    _run_batch_worker,
                                    str(asan_bin),
                                    str(seed_dir),
                                    args.seed,
                                    file_cases,
                                    cli_cases,
                                    q4_cases,
                                    chat_cases,
                                    calc_eval_cases,
                                    calc_gen_cases,
                                    nxt[0],
                                    nxt[1],
                                )
                                in_flight[nfut] = nxt
                        break
        finally:
            if ckpt_fp is not None:
                ckpt_fp.close()

        wall_s = time.perf_counter() - t0
        total_executed = prior_done + done_now
        rate_overall = done_now / wall_s if wall_s > 0 else 0.0
        passed = (
            agg_crashes == 0
            and agg_san == 0
            and agg_timeouts == 0
            and agg_bypasses == 0
            and (total_executed == total_cases or stopped_by_cap)
        )

        corrupted_files_done = min(total_executed, file_cases)
        cli_text_done = min(max(0, total_executed - file_cases), cli_cases)
        q4_done = min(max(0, total_executed - file_cases - cli_cases), q4_cases)
        chat_done = min(max(0, total_executed - file_cases - cli_cases - q4_cases), chat_cases)
        calc_eval_done = min(max(0, total_executed - file_cases - cli_cases - q4_cases - chat_cases), calc_eval_cases)
        calc_gen_done = min(max(0, total_executed - file_cases - cli_cases - q4_cases - chat_cases - calc_eval_cases), calc_gen_cases)
        serve_done = max(0, total_executed - file_cases - cli_cases - q4_cases - chat_cases - calc_eval_cases - calc_gen_cases)
        summary = {
            "status": "PASS" if passed else "FAIL",
            "seed": args.seed,
            "target_cases": total_cases,
            "target_corrupted_file_cases": file_cases,
            "target_cli_and_text_cases": cli_cases,
            "target_q4_cases": q4_cases,
            "target_chat_cases": chat_cases,
            "target_calc_eval_cases": calc_eval_cases,
            "target_calc_gen_cases": calc_gen_cases,
            "target_serve_cases": serve_cases,
            "executed_cases": total_executed,
            "executed_corrupted_file_cases": corrupted_files_done,
            "executed_cli_and_text_cases": cli_text_done,
            "executed_q4_cases": q4_done,
            "executed_chat_cases": chat_done,
            "executed_calc_eval_cases": calc_eval_done,
            "executed_calc_gen_cases": calc_gen_done,
            "executed_serve_cases": serve_done,
            "stopped_by_2h_cap": stopped_by_cap,
            "workers": args.workers,
            "wall_seconds": round(wall_s, 2),
            "cases_per_second": round(rate_overall, 2),
            "exit_code_0": agg_exit_zero,
            "clean_error_exits": agg_clean_error,
            "crashes": agg_crashes,
            "sanitizer_reports": agg_san,
            "timeouts": agg_timeouts,
            "validation_bypasses": agg_bypasses,
            "families": dict(sorted(agg_families.items())),
            "failures": agg_failures,
        }
        print("[fuzz] SUMMARY JSON:")
        print(json.dumps(summary, indent=2), flush=True)
        sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
