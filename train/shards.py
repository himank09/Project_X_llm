"""Token shard format (written by C4, read by C6). Format name: xtok1.

Layout of a shard directory:
  manifest.json      {"format": "xtok1", "dtype": "uint16", "vocab_size", "eos_id",
                      "shards": [{"split": "train"|"val", "file", "tokens", "sha256"}]}
  <file>.bin         raw little-endian uint16 token IDs. Documents are concatenated,
                     each followed by eos_id.

Reading is fail-closed: every shard's size and SHA-256 must match the manifest, and
every token must be < vocab_size, or open_shards() raises. No pickle, no code
execution: shards are plain arrays opened with np.memmap.
"""

import hashlib
import json
import os
from pathlib import Path

import numpy as np

FORMAT = "xtok1"
DTYPE = np.dtype("<u2")


class ShardError(RuntimeError):
    pass


def sha256_file(path, chunk=1 << 24):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def write_shards(out_dir, docs_by_split, vocab_size, eos_id, shard_tokens=1 << 26, extra=None):
    """Write documents (lists of token IDs) to shards plus manifest.json.

    docs_by_split: {"train": iterable of docs, "val": iterable of docs}.
    `extra` adds provenance fields to the manifest (it can't override core keys).
    Returns the manifest dict. Intended for C4 and for tests.
    """
    if vocab_size > 65536:
        raise ValueError("xtok1 stores uint16; vocab_size must be <= 65536")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    shards = []
    for split, docs in docs_by_split.items():
        if split not in ("train", "val"):
            raise ValueError(f"unknown split {split!r}")
        buf, idx = [], 0

        def flush():
            nonlocal buf, idx
            if not buf:
                return
            arr = np.concatenate(buf).astype(DTYPE)
            name = f"{split}_{idx:05d}.bin"
            arr.tofile(out / name)
            shards.append({"split": split, "file": name, "tokens": int(arr.size),
                           "sha256": sha256_file(out / name)})
            buf, idx = [], idx + 1

        n = 0
        for doc in docs:
            a = np.asarray(doc, dtype=np.int64)
            if a.size and (a.min() < 0 or a.max() >= vocab_size):
                raise ValueError(f"token id out of range [0, {vocab_size})")
            buf.append(np.append(a, eos_id))
            n += a.size + 1
            if n >= shard_tokens:
                flush()
                n = 0
        flush()
    manifest = {"format": FORMAT, "dtype": "uint16", "vocab_size": int(vocab_size),
                "eos_id": int(eos_id), "shards": shards}
    for k, v in (extra or {}).items():
        if k in manifest:
            raise ValueError(f"extra key {k!r} would override a core manifest key")
        manifest[k] = v
    tmp = out / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, indent=2))
    os.replace(tmp, out / "manifest.json")
    return manifest


def manifest_sha256(shard_dir):
    return sha256_file(Path(shard_dir) / "manifest.json")


def open_shards(shard_dir, split):
    """Verify and memory-map every shard of one split. Returns (manifest, [memmap])."""
    d = Path(shard_dir)
    m = json.loads((d / "manifest.json").read_text())
    if m.get("format") != FORMAT or m.get("dtype") != "uint16":
        raise ShardError(f"{d}: not an {FORMAT} uint16 manifest")
    entries = [s for s in m["shards"] if s["split"] == split]
    if not entries:
        raise ShardError(f"{d}: no '{split}' shards")
    maps = []
    for s in entries:
        name = s["file"]
        if "/" in name or "\\" in name or name.startswith("."):
            raise ShardError(f"unsafe shard file name {name!r}")
        p = d / name
        size = p.stat().st_size
        if size != 2 * s["tokens"]:
            raise ShardError(f"{p}: {size} bytes, manifest says {2 * s['tokens']}")
        got = sha256_file(p)
        if got != s["sha256"]:
            raise ShardError(f"{p}: SHA-256 {got} != manifest {s['sha256']}")
        mm = np.memmap(p, dtype=DTYPE, mode="r")
        if int(mm.max()) >= m["vocab_size"]:
            raise ShardError(f"{p}: token id >= vocab_size {m['vocab_size']}")
        maps.append(mm)
    return m, maps
