"""Checkpoints with SHA-256 verification (security item S1-C).

A checkpoint is a directory ckpt/step_NNNNNNN/ holding:
  model.safetensors      fp32 weights
  optimizer.safetensors  AdamW state (moments, step, learning rate)
  meta.json              step, tokens seen, run config, data manifest hash
  SHA256SUMS             hashes of the three files above

Writes are atomic: files go into step_NNNNNNN.tmp/, are hashed, then the directory
is renamed into place and `ckpt/latest` is replaced atomically. A crash mid-write
leaves only a .tmp directory, which loading ignores. Loading verifies every hash
first and refuses (raises) on any mismatch. Only safetensors are read, never pickle.
"""

import json
import os
import shutil
from pathlib import Path

import mlx.core as mx
from mlx.utils import tree_flatten, tree_unflatten

from .shards import sha256_file

FILES = ("model.safetensors", "optimizer.safetensors", "meta.json")


class CheckpointError(RuntimeError):
    pass


def _name(step):
    return f"step_{step:07d}"


def save(ckpt_root, step, model, opt, meta, keep_last):
    root = Path(ckpt_root)
    root.mkdir(parents=True, exist_ok=True)
    final, tmp = root / _name(step), root / (_name(step) + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    model.save_weights(str(tmp / "model.safetensors"))
    mx.save_safetensors(str(tmp / "optimizer.safetensors"), dict(tree_flatten(opt.state)))
    (tmp / "meta.json").write_text(json.dumps(meta, indent=2))
    sums = "".join(f"{sha256_file(tmp / f)}  {f}\n" for f in FILES)
    (tmp / "SHA256SUMS").write_text(sums)
    with open(tmp / "SHA256SUMS", "rb") as fh:
        os.fsync(fh.fileno())
    if final.exists():
        shutil.rmtree(final)
    os.replace(tmp, final)
    latest_tmp = root / "latest.tmp"
    latest_tmp.write_text(_name(step) + "\n")
    os.replace(latest_tmp, root / "latest")
    _rotate(root, keep_last)
    return final


def _rotate(root, keep_last):
    done = sorted(p for p in root.glob("step_*") if p.is_dir() and not p.name.endswith(".tmp"))
    for p in done[:-keep_last]:
        shutil.rmtree(p)


def verify(ckpt_dir):
    d = Path(ckpt_dir)
    sums_path = d / "SHA256SUMS"
    if not sums_path.exists():
        raise CheckpointError(f"{d}: no SHA256SUMS")
    expected = {}
    for line in sums_path.read_text().splitlines():
        h, f = line.split("  ", 1)
        expected[f] = h
    if set(expected) != set(FILES):
        raise CheckpointError(f"{d}: SHA256SUMS lists {sorted(expected)}, expected {sorted(FILES)}")
    for f in FILES:
        got = sha256_file(d / f)
        if got != expected[f]:
            raise CheckpointError(f"{d}/{f}: SHA-256 {got} != recorded {expected[f]}")


def latest(ckpt_root):
    p = Path(ckpt_root) / "latest"
    if not p.exists():
        return None
    name = p.read_text().strip()
    if not name.startswith("step_") or "/" in name:
        raise CheckpointError(f"bad latest pointer {name!r}")
    return Path(ckpt_root) / name


def load(ckpt_dir, model, opt):
    """Verify, then load weights and optimizer state in place. Returns meta."""
    d = Path(ckpt_dir)
    try:
        verify(d)
    except (CheckpointError, FileNotFoundError, ValueError) as e:
        others = []
        for p in sorted(d.parent.glob("step_*")):
            if p != d and p.is_dir() and not p.name.endswith(".tmp"):
                try:
                    verify(p)
                    others.append(p.name)
                except Exception:
                    pass
        raise CheckpointError(f"{e}. Refusing to load. Checkpoints that verify: {others or 'none'}") from e
    model.load_weights(str(d / "model.safetensors"), strict=True)
    opt.state = tree_unflatten(list(mx.load(str(d / "optimizer.safetensors")).items()))
    return json.loads((d / "meta.json").read_text())


def save_snapshot(snap_root, step, model):
    """Weights-only snapshot kept permanently for C9 evals, with its own .sha256."""
    root = Path(snap_root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / f"{_name(step)}.safetensors"
    tmp = root / f"{_name(step)}.tmp.safetensors"
    model.save_weights(str(tmp))
    os.replace(tmp, path)
    (root / f"{_name(step)}.sha256").write_text(f"{sha256_file(path)}  {path.name}\n")
    return path
