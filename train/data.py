"""Batches of (seq + 1)-token windows from verified shards.

Training order: every shard is cut into non-overlapping windows (a shard's last
partial window is dropped). One pass ("epoch") visits every window exactly once,
in a permutation seeded by (seed, epoch). The windows for a given global sample
index are a pure function of (seed, index), so resuming at any step reproduces
the exact data order with no saved RNG state.

Validation: the first `max_windows` non-overlapping windows of the val split, in
order, fixed for the whole run.
"""

import numpy as np

from .shards import open_shards


class WindowIndex:
    def __init__(self, maps, seq):
        self.maps, self.win = maps, seq + 1
        counts = [len(m) // self.win for m in maps]
        if sum(counts) == 0:
            raise ValueError(f"shards too small for one window of {self.win} tokens")
        self.starts = np.cumsum([0] + counts)  # window index -> shard via searchsorted
        self.n = int(self.starts[-1])

    def window(self, i):
        s = int(np.searchsorted(self.starts, i, side="right") - 1)
        off = (i - int(self.starts[s])) * self.win
        return self.maps[s][off:off + self.win]


class TrainBatches:
    def __init__(self, shard_dir, seq, batch, seed):
        self.manifest, maps = open_shards(shard_dir, "train")
        self.idx = WindowIndex(maps, seq)
        self.batch, self.seed = batch, seed
        self._perm_epoch, self._perm = None, None

    @property
    def tokens_per_epoch(self):
        return self.idx.n * self.idx.win

    def _perm_for(self, epoch):
        if self._perm_epoch != epoch:
            self._perm = np.random.default_rng([self.seed, epoch]).permutation(self.idx.n)
            self._perm_epoch = epoch
        return self._perm

    def get(self, micro_step):
        """Batch number `micro_step` (0-based, counted over the whole run): int32 [batch, seq+1]."""
        out = np.empty((self.batch, self.idx.win), dtype=np.int32)
        for b in range(self.batch):
            g = micro_step * self.batch + b
            epoch, pos = divmod(g, self.idx.n)
            out[b] = self.idx.window(int(self._perm_for(epoch)[pos]))
        return out

    def epochs_at(self, micro_steps):
        return micro_steps * self.batch / self.idx.n


def val_source_map(shard_dir, seq, n_windows):
    """-> (source names, int16 array [n_windows, seq]: the source of each TARGET token, bytes per token
    per source) for the first n_windows val windows, or None if the manifest predates per-source data.
    Fails loudly if the recorded document lengths don't add up to the val shards."""
    man, maps = open_shards(shard_dir, "val")
    if "val_docs" not in man:
        print("WARNING: val manifest has no per-document sources; logging overall val loss only", flush=True)
        return None
    docs = np.asarray(man["val_docs"], dtype=np.int64).reshape(-1, 2)
    total = sum(len(m) for m in maps)
    if int(docs[:, 1].sum()) != total:
        raise ValueError(f"val_docs lengths sum to {int(docs[:, 1].sum()):,} tokens but val shards hold {total:,}")
    src_of_pos = np.repeat(docs[:, 0].astype(np.int16), docs[:, 1])
    idx, shard_off = WindowIndex(maps, seq), np.cumsum([0] + [len(m) for m in maps])
    out = np.empty((n_windows, seq), dtype=np.int16)
    for i in range(n_windows):
        s = int(np.searchsorted(idx.starts, i, side="right") - 1)
        g = int(shard_off[s]) + (i - int(idx.starts[s])) * idx.win
        out[i] = src_of_pos[g + 1:g + 1 + seq]  # targets are window[1:]
    return man["val_sources"], out, man.get("val_bytes_per_token", {})


def val_batches(shard_dir, seq, batch, max_windows):
    _, maps = open_shards(shard_dir, "val")
    idx = WindowIndex(maps, seq)
    n = min(idx.n, max_windows) // batch * batch
    if n == 0:
        raise ValueError(f"val split has {idx.n} windows; need at least batch={batch}")
    arr = np.stack([idx.window(i) for i in range(n)]).astype(np.int32)
    return [arr[i:i + batch] for i in range(0, n, batch)]
