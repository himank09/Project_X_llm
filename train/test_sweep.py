"""LR sweep compound tests. Run: .venv/bin/python -m unittest train.test_sweep

1. Selection rule: a clear middle winner is picked, an edge winner gives no
   recommendation, a runner-up within one std picks the lower lr, and diverged
   rows are excluded.
2. End to end on TINY (CPU, Markov data): the sweep picks the middle lr. An
   absurd lr (1e30) is recorded as diverged and doesn't stop the sweep. Seed
   confirmation reruns the top lr. A relaunch reuses every finished run.
3. Fail-closed: a run that fails for any reason other than divergence stops the sweep.
"""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from train.shards import write_shards  # noqa: E402
from train.sweep import confirm_until_stable, main, select  # noqa: E402
from train.test_train import EOS, V, markov_docs  # noqa: E402


def r(lr, seed, v, div=False):
    return {"lr": lr, "seed": seed, "final_val_loss": v, "diverged": div}


class TestSweep(unittest.TestCase):
    def test_1_selection_rule(self):
        lrs = [1e-4, 1e-3, 1e-2]
        d = select([r(1e-4, 0, 3.0), r(1e-3, 0, 2.0), r(1e-2, 0, 2.5)], lrs)
        self.assertEqual(d["recommended_lr"], 1e-3)
        d = select([r(1e-4, 0, 1.0), r(1e-3, 0, 2.0), r(1e-2, 0, 2.5)], lrs)
        self.assertIsNone(d["recommended_lr"])
        self.assertIn("edge", d["reason"])
        lrs4 = [1e-4, 3e-4, 1e-3, 1e-2]
        tie = [r(1e-4, 0, 3.0), r(3e-4, 0, 2.02), r(3e-4, 1, 2.06), r(1e-3, 0, 2.00), r(1e-3, 1, 2.04), r(1e-2, 0, 2.6)]
        d = select(tie, lrs4)
        self.assertEqual(d["best_lr"], 1e-3)
        self.assertEqual(d["recommended_lr"], 3e-4)
        self.assertIn("lower", d["reason"])
        d = select([r(1e-4, 0, 3.0), r(1e-3, 0, 2.0), r(1e-2, 0, None, True)], lrs)
        self.assertEqual(d["recommended_lr"], 1e-3)
        self.assertTrue(next(x for x in d["rows"] if x["lr"] == 1e-2)["diverged"])
        self.assertIsNone(select([r(1e-3, 0, None, True)], lrs)["recommended_lr"])
        # CCR finding: confirmed means regress toward the average, so an unconfirmed lucky lr could win the
        # final ranking. The loop must confirm whatever ends up best or recommended (reviewer's scenario).
        lrs5 = [2e-4, 4e-4, 8e-4, 1.6e-3, 3.2e-3]
        res = [r(2e-4, 0, 3.30), r(4e-4, 0, 3.10), r(8e-4, 0, 3.11), r(1.6e-3, 0, 3.12), r(3.2e-3, 0, 3.50)]
        extra = {(4e-4, 1): 3.14, (4e-4, 2): 3.15, (8e-4, 1): 3.13, (8e-4, 2): 3.14, (1.6e-3, 1): 3.13, (1.6e-3, 2): 3.135}
        ran = []
        d = confirm_until_stable(res, lrs5, 2, [1, 2], lambda lr, sd: ran.append((lr, sd)) or r(lr, sd, extra[(lr, sd)]), log=lambda m: None)
        rows = {x["lr"]: x for x in d["rows"]}
        self.assertIn((1.6e-3, 1), ran)  # the lr that rose to the top got confirmed too
        self.assertGreater(rows[d["best_lr"]]["n"], 1)
        self.assertGreater(rows[d["recommended_lr"]]["n"], 1)
        self.assertEqual(len(ran), 6)  # each lr confirmed once, no more

    def test_4_edge_rule(self):
        """D22: best at an edge -> exactly one extra lr one grid step out, confirmed if it wins, then hand to
        Himank; never a second extension; already-confirmed lrs aren't re-run."""
        from train.sweep import sweep_with_edge_rule
        lrs = [2e-4, 4e-4, 8e-4]
        for vals, want_rec, still_edge in (
            ({2e-4: 3.5, 4e-4: 3.3, 8e-4: 3.1, 1.6e-3: 3.2}, 8e-4, False),   # the extension loses: 8e-4 is now interior
            ({2e-4: 3.5, 4e-4: 3.3, 8e-4: 3.1, 1.6e-3: 3.0}, None, True),    # the new lr wins and is the new edge
        ):
            calls = []

            def run_fn(lr, s, vals=vals):
                calls.append((round(lr, 10), s))
                return {"lr": lr, "seed": s, "final_val_loss": vals[round(lr, 10)] + 0.001 * s, "diverged": False}
            results = [{"lr": lr, "seed": 0, "final_val_loss": vals[lr], "diverged": False} for lr in lrs]
            dec, lrs2 = sweep_with_edge_rule(results, lrs, 2, [1, 2], run_fn, 0, log=lambda m: None)
            self.assertEqual(lrs2, [2e-4, 4e-4, 8e-4, 1.6e-3])
            self.assertTrue(dec["needs_himank"])
            self.assertEqual(dec["edge_extended"]["tested_lr"], 1.6e-3)
            self.assertEqual(dec["recommended_lr"], want_rec)
            self.assertEqual(len(calls), len(set(calls)))  # nothing run twice
            self.assertEqual(sum(1 for c in calls if c == (1.6e-3, 0)), 1)
            self.assertEqual(("already extended once" in dec["reason"]), still_edge)
            self.assertFalse(any(c[0] > 1.6e-3 for c in calls))  # never a second extension
        interior = [{"lr": lr, "seed": 0, "final_val_loss": v, "diverged": False} for lr, v in zip(lrs, (3.3, 3.1, 3.2))]
        dec, lrs2 = sweep_with_edge_rule(interior, lrs, 2, [1, 2],
                                         lambda lr, s: {"lr": lr, "seed": s, "final_val_loss": 3.2, "diverged": False}, 0, log=lambda m: None)
        self.assertEqual(lrs2, lrs)
        self.assertNotIn("edge_extended", dec)

    def test_2_end_to_end_and_3_fail_closed(self):
        tmp = Path(tempfile.mkdtemp(prefix="sweeptest_"))
        try:
            write_shards(tmp / "d", {"train": markov_docs(1, 400), "val": markov_docs(2, 40)},
                         vocab_size=V, eos_id=EOS, shard_tokens=30_000)
            base = {"data_dir": str(tmp / "d"), "out_dir": "unused", "model": "TINY", "seq": 64, "micro_batch": 8,
                    "grad_accum": 2, "device": "cpu", "compute": "fp32", "max_epochs": 4.0}
            (tmp / "base.json").write_text(json.dumps(base))
            plan = {"base": str(tmp / "base.json"), "lrs": [3e-5, 3e-3, 1e30], "steps": 60, "warmup_steps": 5,
                    "eval_every": 30, "eval_windows": 32, "confirm_top": 1, "confirm_seeds": [1],
                    "out_root": str(tmp / "sweep"), "log_every": 30}
            (tmp / "plan.json").write_text(json.dumps(plan))
            rep = main(["--plan", str(tmp / "plan.json")])
            rows = {x["lr"]: x for x in rep["decision"]["rows"]}
            print("\n  " + "; ".join(f"{lr:.0e}: {'diverged' if x['diverged'] else round(x['mean'], 3)} (n={x['n']})" for lr, x in rows.items()))
            self.assertTrue(rows[1e30]["diverged"])
            self.assertEqual(rep["decision"]["recommended_lr"], 3e-3)
            self.assertEqual(rows[3e-3]["n"], 2)  # confirmed with a second seed
            self.assertLess(rows[3e-3]["mean"], rows[3e-5]["mean"])
            self.assertTrue((tmp / "sweep" / "sweep.md").exists())

            stamp = {p: p.stat().st_mtime_ns for p in (tmp / "sweep").rglob("summary.json")}
            rep2 = main(["--plan", str(tmp / "plan.json")])
            self.assertEqual(rep2["decision"], rep["decision"])
            self.assertEqual(stamp, {p: p.stat().st_mtime_ns for p in (tmp / "sweep").rglob("summary.json")})

            bad = dict(base, data_dir=str(tmp / "missing"))
            (tmp / "bad.json").write_text(json.dumps(bad))
            (tmp / "badplan.json").write_text(json.dumps(dict(plan, base=str(tmp / "bad.json"), out_root=str(tmp / "s2"))))
            with self.assertRaises(SystemExit) as ctx:
                main(["--plan", str(tmp / "badplan.json")])
            self.assertIn("without a divergence", str(ctx.exception))
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
