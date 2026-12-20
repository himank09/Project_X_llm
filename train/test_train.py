"""C6 compound tests. Run: .venv/bin/python -m unittest train.test_train

1. Shards and data order: round-trip, tamper and out-of-range refusal, a
   deterministic order, and one pass visits every window exactly once.
2. Crash and resume: an interrupted-and-resumed run ends with weights bit-identical
   to an uninterrupted run. A tampered checkpoint is refused, a stale .tmp is
   ignored, and a config change on resume is refused.
3. Learning and guardrails: on Markov-chain data, val loss nears the chain's floor (ln 4),
   validation is logged with the gap, the LR schedule hits its endpoints, and a
   run that would exceed max_epochs refuses to start.
"""

import json
import math
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import mlx.core as mx
import numpy as np
from mlx.utils import tree_flatten

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from train import checkpoint  # noqa: E402
from train.data import TrainBatches, val_batches  # noqa: E402
from train.shards import ShardError, open_shards, write_shards  # noqa: E402
from train.train import RunConfig, lr_at, run  # noqa: E402

V, EOS = 512, 511


def markov_docs(seed, n_docs, length=300, branching=4):
    rng = np.random.default_rng(seed)
    nxt = np.random.default_rng(99).integers(0, V - 1, size=(V, branching))  # shared chain
    docs = []
    for _ in range(n_docs):
        t = int(rng.integers(0, V - 1))
        d = [t]
        for _ in range(length - 1):
            t = int(nxt[t, rng.integers(0, branching)])
            d.append(t)
        docs.append(d)
    return docs


class TestTrain(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="c6test_"))
        cls.data = cls.tmp / "shards"
        write_shards(cls.data, {"train": markov_docs(1, 400), "val": markov_docs(2, 40)},
                     vocab_size=V, eos_id=EOS, shard_tokens=30_000)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def cfg(self, out, **kw):
        base = dict(data_dir=str(self.data), out_dir=str(out), model="TINY", seq=64, micro_batch=4,
                    grad_accum=2, max_steps=12, lr=3e-3, warmup_steps=3, device="cpu", compute="fp32",
                    eval_windows=32, log_every=2, eval_every=4, ckpt_every=4, keep_last=2, snapshot_every=1000)
        base.update(kw)
        return RunConfig(**base)

    def test_1_shards_and_order(self):
        m, maps = open_shards(self.data, "train")
        self.assertGreater(len(maps), 1)  # several shards, so window lookup crosses shards
        self.assertEqual(sum(len(x) for x in maps), 400 * 301)

        a = TrainBatches(self.data, 64, 4, seed=7)
        b = TrainBatches(self.data, 64, 4, seed=7)
        for k in (0, 5, 123):
            self.assertTrue(np.array_equal(a.get(k), b.get(k)))
        self.assertFalse(np.array_equal(a.get(0), TrainBatches(self.data, 64, 4, seed=8).get(0)))

        # One pass covers every window exactly once.
        one = TrainBatches(self.data, 64, 1, seed=3)
        seen = {one.get(k).tobytes() for k in range(one.idx.n)}
        every = {one.idx.window(i).astype(np.int32).tobytes() for i in range(one.idx.n)}
        self.assertEqual(seen, every)

        bad = self.tmp / "bad"
        shutil.copytree(self.data, bad)
        f = bad / m["shards"][0]["file"]
        raw = bytearray(f.read_bytes()); raw[10] ^= 1; f.write_bytes(bytes(raw))
        with self.assertRaises(ShardError):
            open_shards(bad, "train")
        with self.assertRaises(ValueError):
            write_shards(self.tmp / "oob", {"train": [[V]]}, vocab_size=V, eos_id=EOS)

    def test_2_resume_and_tamper(self):
        full, part = self.tmp / "full", self.tmp / "part"
        run(self.cfg(full))
        self.assertEqual(run(self.cfg(part), stop_after=6), 6)
        (part / "ckpt" / "step_0000099.tmp").mkdir()  # simulated crash mid-save
        self.assertEqual(run(self.cfg(part)), 12)

        wf = dict(tree_flatten(mx.load(str(full / "ckpt" / "step_0000012" / "model.safetensors"))))
        wp = dict(tree_flatten(mx.load(str(part / "ckpt" / "step_0000012" / "model.safetensors"))))
        self.assertEqual(wf.keys(), wp.keys())
        for k in wf:
            self.assertTrue(mx.array_equal(wf[k], wp[k]).item(), k)
        steps = [json.loads(l)["step"] for l in (part / "metrics.jsonl").read_text().splitlines()
                 if json.loads(l)["type"] == "train"]
        self.assertEqual(steps, sorted(set(steps)))  # no duplicated steps after resume
        self.assertEqual(sorted(p.name for p in (part / "ckpt").glob("step_*") if not p.name.endswith(".tmp")),
                         ["step_0000008", "step_0000012"])  # keep_last=2

        # Tampered latest checkpoint: refused, and the error names the one that verifies.
        opt_file = part / "ckpt" / "step_0000012" / "optimizer.safetensors"
        raw = bytearray(opt_file.read_bytes()); raw[-5] ^= 1; opt_file.write_bytes(bytes(raw))
        with self.assertRaises(checkpoint.CheckpointError) as ctx:
            run(self.cfg(part, max_steps=16))
        self.assertIn("step_0000008", str(ctx.exception))

        # Config change on resume: refused.
        with self.assertRaises(SystemExit) as ctx:
            run(self.cfg(full, lr=1e-3))
        self.assertIn("lr", str(ctx.exception))

        # Divergence recovery (CCR finding): lr_scale / skip_micro_batches can change on resume only with a
        # recorded reason; they change the trajectory; a cut-off last metrics line doesn't block resume.
        wfull = wf
        for name, change in (("rec_lr", {"lr_scale": 0.5}), ("rec_skip", {"skip_micro_batches": 3})):
            d = self.tmp / name
            run(self.cfg(d), stop_after=6)
            with self.assertRaises(SystemExit) as ctx:
                run(self.cfg(d, **change))
            self.assertIn("override-reason", str(ctx.exception))
            with open(d / "metrics.jsonl", "a") as f:
                f.write('{"type": "train", "st')  # killed mid-write
            self.assertEqual(run(self.cfg(d, **change), override_reason="loss spike at step 6"), 12)
            recs = [json.loads(l) for l in (d / "metrics.jsonl").read_text().splitlines()]
            ov = [r for r in recs if r["type"] == "override"]
            self.assertEqual((len(ov), ov[0]["reason"], ov[0]["at_step"]), (1, "loss spike at step 6", 6))
            meta = json.loads((d / "ckpt" / "step_0000012" / "meta.json").read_text())
            self.assertEqual(meta["overrides"][0]["changed"], {k: [RunConfig.__dataclass_fields__[k].default, v] for k, v in change.items()})
            w = dict(tree_flatten(mx.load(str(d / "ckpt" / "step_0000012" / "model.safetensors"))))
            self.assertFalse(all(mx.array_equal(wfull[k], w[k]).item() for k in w), name)

    def test_4_val_by_source(self):
        """CCR M8/M10: val loss per source and bits per byte. Source 'chain' follows the Markov chain the
        model learns; source 'noise' is uniform random, so its loss must stay near ln(V) while 'chain'
        drops. The overall val loss must equal the old (unsplit) evaluation's value."""
        rng = np.random.default_rng(5)
        chain, noise = markov_docs(3, 12), [rng.integers(0, V - 1, 300).tolist() for _ in range(12)]
        order = [("chain", d) if k % 2 == 0 else ("noise", n) for k, (d, n) in enumerate(zip(chain, noise))]
        val = [d for _, d in order]
        meta = [[0 if s == "chain" else 1, len(d) + 1] for s, d in order]
        d_src = self.tmp / "by_src"
        write_shards(d_src, {"train": markov_docs(1, 400), "val": val}, vocab_size=V, eos_id=EOS, shard_tokens=2_000,
                     extra={"val_sources": ["chain", "noise"], "val_docs": meta,
                            "val_bytes_per_token": {"chain": 2.0, "noise": 4.0}})
        d_old = self.tmp / "by_src_old"  # same tokens, no per-source data: the old evaluation path
        write_shards(d_old, {"train": markov_docs(1, 400), "val": val}, vocab_size=V, eos_id=EOS, shard_tokens=2_000)
        kw = dict(max_steps=150, warmup_steps=10, eval_every=150, ckpt_every=150, micro_batch=8)
        run(self.cfg(self.tmp / "src_new", data_dir=str(d_src), **kw))
        run(self.cfg(self.tmp / "src_old", data_dir=str(d_old), **kw))
        new = [json.loads(l) for l in (self.tmp / "src_new" / "metrics.jsonl").read_text().splitlines() if '"val"' in l][-1]
        old = [json.loads(l) for l in (self.tmp / "src_old" / "metrics.jsonl").read_text().splitlines() if '"val"' in l][-1]
        self.assertAlmostEqual(new["val_loss"], old["val_loss"], places=3)
        by = new["val_by_source"]
        self.assertLess(by["chain"], by["noise"] - 1.0)
        self.assertGreater(by["noise"], math.log(V) - 0.7)
        self.assertAlmostEqual(new["val_bpb_by_source"]["chain"], by["chain"] / (math.log(2) * 2.0), places=4)
        self.assertNotIn("val_by_source", old)
        print(f"\n  by source {by} | overall {new['val_loss']} (old path {old['val_loss']}) | bpb {new['val_bpb']}")
        # Exact mapping check: sources use disjoint token ranges and odd lengths, several shards, so every target
        # token's source is known from its value (an <|eos|> target belongs to the document it ends).
        from train.data import val_batches, val_source_map
        r2 = np.random.default_rng(6)
        docs2 = [(k % 2, r2.integers(0, V // 2, int(r2.integers(37, 211))).tolist()) for k in range(40)]
        docs2 = [(s, [x + (V // 2 if s else 0) for x in d if x + (V // 2 if s else 0) < V - 1]) for s, d in docs2]
        d_map = self.tmp / "by_src_map"
        write_shards(d_map, {"train": markov_docs(1, 10), "val": [d for _, d in docs2]}, vocab_size=V, eos_id=EOS,
                     shard_tokens=1_500, extra={"val_sources": ["lo", "hi"], "val_docs": [[s, len(d) + 1] for s, d in docs2]})
        vb = val_batches(d_map, 64, 4, 10_000)
        names, smap, _ = val_source_map(d_map, 64, len(vb) * 4)
        y = np.concatenate(vb)[:, 1:]
        prev = np.concatenate(vb)[:, :-1]
        tok_src = np.where(y == EOS, (prev >= V // 2).astype(int), (y >= V // 2).astype(int))
        self.assertTrue(np.array_equal(smap, tok_src))

    def test_3_learning_and_guardrails(self):
        out = self.tmp / "learn"
        cfg = self.cfg(out, max_steps=300, warmup_steps=10, eval_every=100, ckpt_every=150, micro_batch=8)
        run(cfg)
        recs = [json.loads(l) for l in (out / "metrics.jsonl").read_text().splitlines()]
        tr = [r for r in recs if r["type"] == "train"]
        va = [r for r in recs if r["type"] == "val"]
        print(f"\n  train loss {tr[0]['loss']:.3f} -> {tr[-1]['loss']:.3f} (ln V = {math.log(V):.3f}); "
              f"val {[r['val_loss'] for r in va]}; gap {va[-1]['gap']:+.3f}")
        # The chain has 4 successors per token, so the floor is about ln 4 = 1.39; uniform is ln V = 6.24.
        self.assertLess(va[-1]["val_loss"], 2.0)
        self.assertEqual([r["step"] for r in va], [100, 200, 300])
        self.assertLess(va[-1]["val_loss"], va[0]["val_loss"])
        self.assertLess(abs(va[-1]["gap"]), 0.5)
        summary = json.loads((out / "summary.json").read_text())
        self.assertEqual(summary["steps"], 300)
        self.assertTrue((out / "snapshots" / "step_0000300.safetensors").exists())

        self.assertAlmostEqual(lr_at(0, cfg), cfg.lr / cfg.warmup_steps)
        self.assertAlmostEqual(lr_at(cfg.warmup_steps - 1, cfg), cfg.lr)
        self.assertAlmostEqual(lr_at(cfg.steps, cfg), cfg.lr * cfg.min_lr_ratio)

        with self.assertRaises(SystemExit) as ctx:
            run(self.cfg(self.tmp / "toolong", max_steps=100_000))
        self.assertIn("max_epochs", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
