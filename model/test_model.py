"""C5 compound tests. Run: .venv/bin/python -m unittest model.test_model

1. Structure: D6 parameter count, W1 names and shapes, init loss, causality.
2. Seam to C7: MLX (fp32, CPU) == runtime/ref_forward.py == the C runtime,
   on a TINY model with non-unit norm weights, max abs logit diff <= 1e-4.
3. Training: mixed precision with bias-corrected AdamW cuts the loss on a
   repeated batch by at least 70% in 40 steps; bias correction is on.
"""

import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import mlx.core as mx
import mlx.nn as nn
import numpy as np
from mlx.utils import tree_flatten

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from model.config import D6, TINY  # noqa: E402
from model.model import GPT, loss_fn, make_optimizer  # noqa: E402
from model.weights import from_w1_dict, to_w1_dict  # noqa: E402
from runtime import export as rt_export  # noqa: E402
from runtime import ref_forward  # noqa: E402

XLM_BIN = ROOT / "runtime" / "xlm"


class TestModel(unittest.TestCase):
    def test_1_structure(self):
        mx.set_default_device(mx.cpu)
        model = GPT(D6)
        n = sum(v.size for _, v in tree_flatten(model.parameters()))
        self.assertEqual(n, 110_119_680)
        self.assertEqual(n, D6.param_count())

        w = to_w1_dict(model)
        specs = rt_export._tensor_specs(D6.to_w1())
        self.assertEqual(sorted(k for k in w if k != "config"), sorted(k for k, _, _ in specs))
        for key, shape, _ in specs:
            self.assertEqual(tuple(w[key].shape), shape, key)

        # Loss at init is close to ln(V): the model starts near-uniform.
        x = mx.array(np.random.default_rng(0).integers(0, D6.vocab_size, (2, 65)))
        loss = loss_fn(model, x[:, :-1], x[:, 1:]).item()
        self.assertLess(abs(loss - math.log(D6.vocab_size)), 0.3, loss)

        # Causality: changing token t changes no logits before t.
        tiny = GPT(TINY)
        ids = mx.array(np.random.default_rng(1).integers(0, TINY.vocab_size, (1, 32)))
        ids2 = mx.array(np.array(ids).copy())
        ids2[0, 20] = (ids[0, 20].item() + 1) % TINY.vocab_size
        a, b = np.array(tiny(ids)), np.array(tiny(ids2))
        self.assertEqual(float(np.abs(a[0, :20] - b[0, :20]).max()), 0.0)
        self.assertGreater(float(np.abs(a[0, 20:] - b[0, 20:]).max()), 0.0)

        with self.assertRaises(ValueError):
            tiny(mx.zeros((1, TINY.max_seq + 1), dtype=mx.int32))

    def test_2_seam_to_runtime(self):
        mx.set_default_device(mx.cpu)  # MLX GPU "fp32" is TF32-like (Stage 0 finding)
        model = GPT(TINY, seed=3)
        w = to_w1_dict(model)
        rng = np.random.default_rng(4)
        for k in w:  # non-unit norms, so a norm-weight bug can't hide behind 1.0
            if k.endswith("norm"):
                w[k] = (1.0 + 0.3 * rng.standard_normal(w[k].shape)).astype(np.float32)
        model = from_w1_dict(w, TINY)
        self.assertTrue(np.array_equal(to_w1_dict(model)["final_norm"], w["final_norm"]))

        ids = rng.integers(0, TINY.vocab_size, 40).tolist()
        mlx_logits = np.array(model(mx.array([ids]))[0])
        ref = ref_forward.forward(w, ids)
        d_ref = float(np.abs(mlx_logits - ref).max())
        print(f"\n  MLX vs ref_forward max abs diff: {d_ref:.2e}")
        self.assertLessEqual(d_ref, 1e-4)

        self.assertTrue(XLM_BIN.exists(), f"build the runtime first: make -C runtime xlm ({XLM_BIN})")
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "tiny.xlm"
            rt_export.export_xlm(w, path, quant="f32")
            dump = Path(td) / "logits.bin"
            proc = subprocess.run(
                [str(XLM_BIN), str(path), "--ids", ",".join(map(str, ids)), "--steps", "0",
                 "--threads", "1", "--dump-logits", str(dump)],
                capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            c_logits = np.fromfile(dump, dtype="<f4").reshape(len(ids), TINY.vocab_size)
        d_c = float(np.abs(mlx_logits - c_logits).max())
        print(f"  MLX vs C runtime max abs diff: {d_c:.2e}")
        self.assertLessEqual(d_c, 1e-4)

    def test_3_training_step(self):
        mx.set_default_device(mx.gpu)
        model = GPT(TINY, compute_dtype=mx.bfloat16, seed=5)
        opt = make_optimizer(3e-3, weight_decay=0.0)
        self.assertTrue(all(o.bias_correction for o in opt.optimizers))
        self.assertEqual(model.tok_emb.weight.dtype, mx.float32)  # fp32 master weights

        data = mx.array(np.random.default_rng(6).integers(0, TINY.vocab_size, (4, 65)))
        x, y = data[:, :-1], data[:, 1:]
        lg = nn.value_and_grad(model, loss_fn)
        losses = []
        for _ in range(40):
            loss, grads = lg(model, x, y)
            opt.update(model, grads)
            mx.eval(loss, model.parameters(), opt.state)
            losses.append(loss.item())
        print(f"\n  loss {losses[0]:.3f} -> {losses[-1]:.3f}")
        self.assertTrue(all(math.isfinite(v) for v in losses))
        self.assertLess(losses[-1], 0.3 * losses[0])
        self.assertEqual(model.tok_emb.weight.dtype, mx.float32)


if __name__ == "__main__":
    unittest.main()
