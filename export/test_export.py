"""Export compound tests. Run: .venv/bin/python -m unittest export.test_export

1. A trained TINY snapshot exports to f32 and q8. f32 logits match MLX within 2e-3 with
   identical top-1, q8 keeps cosine >= 0.999, and greedy runtime output matches MLX. The
   manifest's file hashes are correct, and the runtime refuses a different vocab file
   (hash bound in the header).
2. Fail-closed: a tampered snapshot is refused, an existing output isn't overwritten, a
   parity failure (planted by corrupting the weights) leaves nothing at --out, NaN logits
   fail every gate, and q4 without an explicit bar is refused.
"""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from export import export_model as em  # noqa: E402
from runtime.export import export_vocab  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.shards import sha256_file, write_shards  # noqa: E402
from train.train import RunConfig, run  # noqa: E402


class TestExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="exporttest_"))
        texts = em.PROBES + ["the force on a body equals mass times acceleration.\n", "x squared derivative is two x.\n"]
        tok = Tokenizer.train(texts * 60, vocab_size=400)
        cls.tok_path = cls.tmp / "tok.json"
        tok.save(str(cls.tok_path))
        docs = [tok.encode(t) for t in texts * 300]
        write_shards(cls.tmp / "d", {"train": docs, "val": docs[:120]}, vocab_size=tok.vocab_size,
                     eos_id=tok.special_id("<|eos|>"), shard_tokens=100_000)
        cls.run_dir = cls.tmp / "run"
        run(RunConfig(data_dir=str(cls.tmp / "d"), out_dir=str(cls.run_dir), model="TINY", seq=64, micro_batch=8,
                      grad_accum=1, max_steps=60, lr=3e-3, warmup_steps=5, device="cpu", compute="fp32",
                      eval_windows=8, log_every=30, eval_every=60, ckpt_every=60, snapshot_every=60))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_1_export_and_parity(self):
        out = self.tmp / "dist"
        man = em.export(self.run_dir, "step_0000060", self.tok_path, out)
        print(f"\n  f32 {man['parity']['f32']}\n  q8  {man['parity']['q8']}")
        self.assertLessEqual(man["parity"]["f32"]["max_abs_logit_diff"], em.F32_MAX_ABS)
        self.assertEqual(man["parity"]["f32"]["top1_agreement"], 1.0)
        self.assertGreaterEqual(man["parity"]["q8"]["min_cosine"], em.Q8_MIN_COS)
        self.assertTrue(man["parity"]["f32"]["greedy_matches_mlx"])
        self.assertTrue(man["parity"]["f32"]["chat_matches_mlx"])  # W4 --chat path
        self.assertEqual(man["parity"]["f32"]["longest_probe"], json.loads((self.run_dir / "model_config.json").read_text())["max_seq"])  # long probe reaches max_seq
        self.assertIn(man["files_sha256"]["model_q8.xlm"], man["run"])  # a real hash, not a placeholder
        self.assertFalse((self.tmp / "dist.tmp").exists())
        for name, sha in man["files_sha256"].items():
            self.assertEqual(sha256_file(out / name), sha, name)
        other = Tokenizer.train(["completely different text corpus here"] * 60, vocab_size=400)
        export_vocab(other, self.tmp / "other.vocab")
        r = subprocess.run([str(em.XLM), str(out / "model_q8.xlm"), "--vocab", str(self.tmp / "other.vocab"),
                            "--ids", "1,2", "--steps", "1"], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)

    def test_2_fail_closed(self):
        bad = self.tmp / "run_bad"
        shutil.copytree(self.run_dir, bad)
        p = bad / "snapshots" / "step_0000060.safetensors"
        raw = bytearray(p.read_bytes()); raw[-7] ^= 1; p.write_bytes(bytes(raw))
        with self.assertRaises(em.ExportError) as ctx:
            em.export(bad, "step_0000060", self.tok_path, self.tmp / "dist_bad")
        self.assertIn("refusing", str(ctx.exception))

        done = self.tmp / "dist_done"
        em.export(self.run_dir, "step_0000060", self.tok_path, done, quants=("f32",))
        with self.assertRaises(em.ExportError):
            em.export(self.run_dir, "step_0000060", self.tok_path, done, quants=("f32",))

        real = em.to_w1_dict

        def corrupt(model):
            w = real(model)
            k = next(k for k in w if np.asarray(w[k]).ndim == 2)
            w[k] = np.asarray(w[k]) * 1.05
            return w
        with mock.patch.object(em, "to_w1_dict", corrupt):
            with self.assertRaises(em.ExportError) as ctx:
                em.export(self.run_dir, "step_0000060", self.tok_path, self.tmp / "dist_corrupt", quants=("f32",))
        self.assertIn("parity failed", str(ctx.exception))
        self.assertFalse((self.tmp / "dist_corrupt").exists())  # nothing runnable left at --out

        with mock.patch.object(em.np, "fromfile", lambda *a, **k: np.full(a[0].stat().st_size // 4, np.nan, "<f4")):
            with self.assertRaises(em.ExportError) as ctx:
                em.export(self.run_dir, "step_0000060", self.tok_path, self.tmp / "dist_nan", quants=("f32",))
        self.assertIn("non-finite", str(ctx.exception))

        with self.assertRaises(em.ExportError) as ctx:
            em.export(self.run_dir, "step_0000060", self.tok_path, self.tmp / "dist_q4", quants=("q4",))
        self.assertIn("--q4-min-cosine", str(ctx.exception))
        # W3 (int4) is verified (other session, 2026-12-20): with a bar, q4 exports and the bar is applied;
        # an impossible bar is refused with nothing left at --out.
        man = em.export(self.run_dir, "step_0000060", self.tok_path, self.tmp / "dist_q4b", quants=("q4",),
                        q4_min_cosine=0.99)
        self.assertGreaterEqual(man["parity"]["q4"]["min_cosine"], 0.99)
        self.assertEqual(man["thresholds"]["q4_min_cosine"], 0.99)
        print(f"\n  q4 {man['parity']['q4']}")
        with self.assertRaises(em.ExportError) as ctx:
            em.export(self.run_dir, "step_0000060", self.tok_path, self.tmp / "dist_q4c", quants=("q4",), q4_min_cosine=1.01)
        self.assertIn("q4 parity failed", str(ctx.exception))
        self.assertFalse((self.tmp / "dist_q4c").exists())


if __name__ == "__main__":
    unittest.main()
