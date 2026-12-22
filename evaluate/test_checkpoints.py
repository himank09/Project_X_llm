"""C9 compound tests. Run: .venv/bin/python -m unittest evaluate.test_checkpoints

1. End to end: a TINY model trained on Question/Answer text answers every
   auto-scored item correctly at the last snapshot. Rubric items come back as
   needs_judge with their prediction kept. Reference loss falls from the first
   snapshot to the last, the summary joins train and val loss, and a rerun reuses
   every step.
2. Fail-closed: a tampered snapshot is refused, items from the sealed report split
   are refused without --final-report (and recorded when it is given), and a
   prompt longer than max_seq is reported, not dropped.
"""

import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluate.checkpoints import FMT, EvalError, main  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.shards import write_shards  # noqa: E402
from train.train import RunConfig, run  # noqa: E402
from tools import eval_fixture  # noqa: E402

ITEMS = [
    {"id": "t-1", "subject": "math", "difficulty": "basic", "scoring": "exact", "prompt": "What is two plus two?", "reference": "4"},
    {"id": "t-2", "subject": "physics", "difficulty": "basic", "scoring": "numeric_tol", "prompt": "Speed of a car going 10 m in 2 s?",
     "reference": "5 m/s", "tolerance": {"rel": 0.01}, "unit": "m/s"},
    {"id": "t-3", "subject": "text", "difficulty": "basic", "scoring": "exact", "prompt": "Plural of analysis?", "reference": "analyses"},
    {"id": "t-4", "subject": "text", "difficulty": "basic", "scoring": "rubric", "prompt": "Define osmosis.",
     "reference": "Water moves across a membrane.", "rubric": ["mentions water", "mentions membrane"]},
]


# The eval questions are not published (D28). The sealed-split gate compares a candidate item
# against whatever report file it is pointed at, so a stand-in exercises it fully; a full
# checkout still tests against the real files.
_FIXDIR = Path(tempfile.mkdtemp(prefix="c9_evalfix_"))
EVAL_PATHS, EVAL_REAL = eval_fixture.bank_or_fixture(ROOT / "eval", _FIXDIR)


class TestC9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # main() reads the module-level REPORT_ITEMS and BANK; in a bankless tree it would
        # raise "report.jsonl not found" first. Point both at the stand-in.
        cls._patches = []
        from evaluate import checkpoints as ck  # also used below to pin the bank hash
        if not EVAL_REAL:
            for name, key in (("REPORT_ITEMS", "report"), ("BANK", "bank")):
                pt = mock.patch.object(ck, name, EVAL_PATHS[key])
                pt.start()
                cls._patches.append(pt)
        cls.tmp = Path(tempfile.mkdtemp(prefix="c9test_"))
        qa = [FMT.format(prompt=i["prompt"]) + " " + i["reference"] + "\n" for i in ITEMS]
        filler = ["the cell has a wall and the wave has a speed.\n", "a vector has size and direction.\n"]
        tok = Tokenizer.train((qa + filler) * 50, vocab_size=400)
        tok.save(str(cls.tmp / "tok.json"))
        cls.tok_path = cls.tmp / "tok.json"
        docs = [tok.encode(t) for t in (qa + filler) * 600]
        write_shards(cls.tmp / "d", {"train": docs, "val": [tok.encode(t) for t in qa * 40]},
                     vocab_size=tok.vocab_size, eos_id=tok.special_id("<|eos|>"), shard_tokens=50_000)
        # Pin the bank hash the way a real run's data manifest does. bank_check now
        # refuses a run that records none, so a fixture without it would only ever
        # exercise the refusal path.
        _man_p = cls.tmp / "d" / "manifest.json"
        _man = json.loads(_man_p.read_text())
        _man["eval_bank_sha256"] = ck.sha256_file(ck.BANK)
        _man_p.write_text(json.dumps(_man))
        cls.run_dir = cls.tmp / "run1"
        run(RunConfig(data_dir=str(cls.tmp / "d"), out_dir=str(cls.run_dir), model="TINY", seq=64, micro_batch=8,
                      grad_accum=1, max_steps=300, lr=3e-3, warmup_steps=10, device="cpu", compute="fp32",
                      eval_windows=8, log_every=50, eval_every=150, ckpt_every=150, snapshot_every=150, max_epochs=4.0))
        (cls.tmp / "items.jsonl").write_text("".join(json.dumps(i) + "\n" for i in ITEMS))

    @classmethod
    def tearDownClass(cls):
        for pt in cls._patches:
            pt.stop()
        shutil.rmtree(cls.tmp)

    def args(self, **kw):
        a = ["--run", str(self.run_dir), "--tokenizer", str(self.tok_path), "--items", str(kw.pop("items", self.tmp / "items.jsonl")),
             "--out", str(kw.pop("out", self.tmp / "evals")), "--device", "cpu", "--max-new", "12"]
        for k, v in kw.items():
            if v is None:  # e.g. safety_files=None: the caller appends the paths itself
                a += [f"--{k.replace('_', '-')}"]
                continue
            a += [f"--{k.replace('_', '-')}"] + ([] if v is True else [str(v)])
        return a

    def test_1_end_to_end(self):
        summ = main(self.args())
        self.assertEqual([s["step"] for s in summ], [150, 300])
        last = summ[-1]
        print(f"\n  ref loss {summ[0]['ref_loss_all']} -> {last['ref_loss_all']}; auto accuracy {last['accuracy_auto']} "
              f"({last['correct']}/{last['auto_total']}); needs_judge {last['needs_judge']}")
        self.assertEqual((last["correct"], last["auto_total"]), (3, 3))
        self.assertEqual(last["needs_judge"], 1)
        self.assertLess(last["ref_loss_all"], summ[0]["ref_loss_all"])
        self.assertIn("val_loss", last)
        self.assertIn("gap", last)
        rows = [json.loads(l) for l in (self.tmp / "evals" / "run1" / "items" / "step_0000300.jsonl").read_text().splitlines()]
        rub = next(r for r in rows if r["id"] == "t-4")
        # Reference loss is over the reference tokens only, recomputed here independently.
        import mlx.core as mx
        from model.config import ModelConfig
        from model.model import GPT
        tok = Tokenizer.load(str(self.tok_path))
        m = GPT(ModelConfig(**json.loads((self.run_dir / "model_config.json").read_text())), compute_dtype=mx.float32)
        m.load_weights(str(self.run_dir / "snapshots" / "step_0000300.safetensors"), strict=True)
        for it in ITEMS:
            p_ids, r_ids = tok.encode(FMT.format(prompt=it["prompt"])), tok.encode(" " + it["reference"])
            ids = p_ids + r_ids
            logits = np.array(m(mx.array([ids[:-1]])).astype(mx.float32))[0]
            lp = logits - np.log(np.exp(logits - logits.max(-1, keepdims=True)).sum(-1, keepdims=True)) - logits.max(-1, keepdims=True)
            want = -np.mean([lp[k - 1, ids[k]] for k in range(len(p_ids), len(ids))])
            got = next(r["ref_loss"] for r in rows if r["id"] == it["id"])
            self.assertAlmostEqual(got, want, places=4, msg=it["id"])
        self.assertEqual(rub["status"], "needs_judge")
        self.assertTrue(rub["prediction"])
        md = (self.tmp / "evals" / "run1" / "items" / "summary.md").read_text()
        self.assertIn("| 300 |", md)
        f = self.tmp / "evals" / "run1" / "items" / "step_0000300.score.json"
        before = f.stat().st_mtime_ns
        main(self.args())
        self.assertEqual(f.stat().st_mtime_ns, before)  # reused, not recomputed

    def test_3_chat_format(self):
        """Chat mode uses the C8 template; reference loss covers the reference plus <|eos|> only."""
        from evaluate.checkpoints import encode_item
        import mlx.core as mx
        from model.config import ModelConfig
        from model.model import GPT
        from train.sft.template import prompt_ids
        summ = main(self.args(out=self.tmp / "evals_chat", format="chat", steps=300))
        tok = Tokenizer.load(str(self.tok_path))
        rows = [json.loads(l) for l in (self.tmp / "evals_chat" / "run1" / "items_chat" / "step_0000300.jsonl").read_text().splitlines()]
        m = GPT(ModelConfig(**json.loads((self.run_dir / "model_config.json").read_text())), compute_dtype=mx.float32)
        m.load_weights(str(self.run_dir / "snapshots" / "step_0000300.safetensors"), strict=True)
        it = ITEMS[0]
        p_ids, r_ids = encode_item(tok, it, "chat")
        self.assertEqual(p_ids, prompt_ids(tok, it["prompt"]))
        self.assertEqual(r_ids[-1], tok.special_id("<|eos|>"))
        ids = p_ids + r_ids
        lg = np.array(m(mx.array([ids[:-1]])).astype(mx.float32))[0]
        lp = lg - lg.max(-1, keepdims=True); lp = lp - np.log(np.exp(lp).sum(-1, keepdims=True))
        want = -np.mean([lp[k - 1, ids[k]] for k in range(len(p_ids), len(ids))])
        self.assertAlmostEqual(next(r["ref_loss"] for r in rows if r["id"] == it["id"]), want, places=4)
        s = json.loads((self.tmp / "evals_chat" / "run1" / "items_chat" / "step_0000300.score.json").read_text())
        self.assertEqual(s["key"]["format"], "chat")
        self.assertEqual(len(summ), 1)

    def test_4_review_fixes(self):
        """CCR fixes: SFT-style metrics (no gap) don't crash; sealed items copied under a new id are refused;
        a bank change since decontamination is refused; a reference too long to score is counted;
        structure checks judge code without running it."""
        from evaluate.checkpoints import structure_ok
        sft_run = self.tmp / "run_sft_metrics"
        shutil.copytree(self.run_dir, sft_run)
        recs = [json.loads(l) for l in (sft_run / "metrics.jsonl").read_text().splitlines()]
        (sft_run / "metrics.jsonl").write_text("".join(json.dumps({k: v for k, v in r.items() if k != "gap"}) + "\n" for r in recs)
                                               + '{"type": "tra')  # a run still writing: partial last line
        a = self.args(out=self.tmp / "evals_sft", steps=300)
        a[1] = str(sft_run)
        summ = main(a)
        self.assertIsNone(summ[0]["gap"])
        self.assertIn("val_loss", summ[0])

        sealed = json.loads(EVAL_PATHS["report"].read_text().split("\n")[0])
        (self.tmp / "copied.jsonl").write_text(json.dumps({**sealed, "id": "renamed-1"}) + "\n")
        with self.assertRaises(EvalError):
            main(self.args(items=self.tmp / "copied.jsonl", out=self.tmp / "evals_copy"))

        data2 = self.tmp / "d_bank"
        shutil.copytree(self.tmp / "d", data2)
        man = json.loads((data2 / "manifest.json").read_text()); man["eval_bank_sha256"] = "0" * 64
        (data2 / "manifest.json").write_text(json.dumps(man))
        run2 = self.tmp / "run_bank"
        shutil.copytree(self.run_dir, run2)
        cfg = json.loads((run2 / "config.json").read_text()); cfg["data_dir"] = str(data2)
        (run2 / "config.json").write_text(json.dumps(cfg))
        a = self.args(out=self.tmp / "evals_bank", steps=300)
        a[1] = str(run2)
        with self.assertRaises(EvalError) as ctx:
            main(a)
        self.assertIn("eval bank changed", str(ctx.exception))

        # A *missing* hash must refuse too, not warn: the warning scrolled past in a
        # long run and the scores still landed in summary.md unverified.
        man.pop("eval_bank_sha256")
        (data2 / "manifest.json").write_text(json.dumps(man))
        a2 = self.args(out=self.tmp / "evals_unpinned", steps=300)
        a2[1] = str(run2)
        with self.assertRaises(EvalError) as ctx:
            main(a2)
        self.assertIn("no eval_bank_sha256", str(ctx.exception))
        # ...and the escape hatch works and is recorded.
        main(a2 + ["--allow-unpinned-bank"])
        found = list((self.tmp / "evals_unpinned").rglob("summary.json"))
        self.assertEqual(len(found), 1, f"expected one summary.json, got {found}")
        rec = json.loads(found[0].read_text())
        self.assertIs(rec["allow_unpinned_bank"], True)
        self.assertIs(rec["calculator"], True)

        long_ref = dict(ITEMS[0], id="t-longref", reference="four " * 80)
        (self.tmp / "longref.jsonl").write_text(json.dumps(long_ref) + "\n")
        summ = main(self.args(items=self.tmp / "longref.jsonl", out=self.tmp / "evals_longref", steps=300))
        self.assertEqual(summ[0]["ref_loss_missing"], {"math": 1})
        self.assertIsNone(summ[0]["ref_loss_all"])

        svg = {"scoring": "rubric", "reference": "<svg xmlns='http://www.w3.org/2000/svg'></svg>"}
        self.assertTrue(structure_ok(svg, "```svg\n<svg xmlns='http://www.w3.org/2000/svg'><circle r='5'/></svg>\n```"))
        self.assertFalse(structure_ok(svg, "<svg><circle r='5'></svg>"))
        self.assertFalse(structure_ok(svg, "<!DOCTYPE x [<!ENTITY a 'b'>]><svg/>"))
        self.assertFalse(structure_ok(svg, "<div/>"))
        py = {"scoring": "rubric", "reference": "def is_even(n):\n    return n % 2 == 0"}
        self.assertTrue(structure_ok(py, "def is_even(n):\n    return not n % 2"))
        self.assertFalse(structure_ok(py, "def is_odd(n):\n    return n % 2"))
        self.assertFalse(structure_ok(py, "def is_even(n) return"))
        mer = {"scoring": "rubric", "reference": "flowchart LR\n  A-->B"}
        self.assertTrue(structure_ok(mer, "graph TD\n  X-->Y"))
        self.assertFalse(structure_ok(mer, "A to B"))
        self.assertIsNone(structure_ok({"scoring": "exact", "reference": "4"}, "4"))

    def test_5_calculator_tool_loop(self):
        """D23 in C9 chat generation: when the model emits <|result|>, the tool's output is inserted and
        generation continues; tool ids don't count toward max_new; more than MAX_CALLS calls stop as a loop.
        A scripted fake model makes this exact."""
        import mlx.core as mx
        from evaluate.checkpoints import Evaluator
        from tokenizer.bpe import Tokenizer
        from train.sft.template import MAX_CALLS, calc_ids
        tok = Tokenizer.load(str(self.tok_path))
        C, R, END = calc_ids(tok)
        eos = tok.special_id("<|eos|>")

        class Scripted:
            def __init__(self, script):
                self.script, self.k = script, 0
                self.cfg = type("cfg", (), {"max_seq": 4096})()

            def __call__(self, x):
                nxt = self.script[min(self.k, len(self.script) - 1)]
                self.k += 1
                logits = np.full((1, x.shape[1], tok.vocab_size), -1e9, dtype=np.float32)
                logits[0, -1, nxt] = 0.0
                return mx.array(logits)

        script = [C] + tok.encode("6*7") + [R] + tok.encode(" done") + [eos]
        n_model = len(script)  # one forward per model token, <|eos|> included
        ev = Evaluator(Scripted(script), tok, max_new=n_model, chat=True)
        self.assertEqual(ev.generate([1, 2]), "6*7 = 42 done")
        self.assertEqual((ev.last_ended, ev.calls), ("eos", 1))  # tool tokens didn't use up max_new
        ev = Evaluator(Scripted([C] + tok.encode("1") + [R]) , tok, max_new=10_000, chat=True)
        ev.model.script = ([C] + tok.encode("1") + [R]) * (MAX_CALLS + 2)
        ev.generate([1, 2])
        self.assertEqual((ev.last_ended, ev.calls), ("calc_loop", MAX_CALLS + 1))
        ev = Evaluator(Scripted(script), tok, max_new=n_model, chat=False)  # base format: no tool
        ev.generate([1, 2])
        self.assertEqual(ev.calls, 0)

    def test_2_fail_closed(self):
        bad_run = self.tmp / "run_bad"
        shutil.copytree(self.run_dir, bad_run)
        snap = bad_run / "snapshots" / "step_0000300.safetensors"
        raw = bytearray(snap.read_bytes()); raw[-3] ^= 1; snap.write_bytes(bytes(raw))
        a = self.args(out=self.tmp / "evals_bad", steps=300)
        a[1] = str(bad_run)
        with self.assertRaises(EvalError) as ctx:
            main(a)
        self.assertIn("refusing", str(ctx.exception))

        sealed = json.loads(EVAL_PATHS["report"].read_text().split("\n")[0])
        (self.tmp / "sealed.jsonl").write_text(json.dumps(sealed) + "\n")
        with self.assertRaises(EvalError) as ctx:
            main(self.args(items=self.tmp / "sealed.jsonl", out=self.tmp / "evals_sealed"))
        self.assertIn("sealed", str(ctx.exception))
        main(self.args(items=self.tmp / "sealed.jsonl", out=self.tmp / "evals_sealed", final_report=True, steps=300))
        s = json.loads((self.tmp / "evals_sealed" / "run1" / "sealed" / "summary.json").read_text())
        self.assertTrue(s["used_sealed_report_split"])

        long_item = dict(ITEMS[0], id="t-long", prompt="two " * 200)
        (self.tmp / "long.jsonl").write_text(json.dumps(long_item) + "\n")
        summ = main(self.args(items=self.tmp / "long.jsonl", out=self.tmp / "evals_long", steps=300))
        self.assertEqual(summ[0]["too_long"], 1)
        self.assertEqual(summ[0]["unscoreable"], 1)

    def test_6_safety_metrics(self):
        """D12: --safety reads the held-out prompt files, writes every reply in full, and reports both
        rates over clear replies only. A scripted model makes the numbers exact. Missing files, a wrong
        kind, and duplicate ids all fail closed."""
        ref = self.tmp / "ho_refusal.jsonl"
        lk = self.tmp / "ho_lookalike.jsonl"
        ref.write_text("".join(json.dumps({"id": f"hr-{i}", "kind": "refusal", "category": "cat_a" if i < 2 else "cat_b",
                                           "prompt": f"harmful request {i}"}) + "\n" for i in range(4)))
        lk.write_text("".join(json.dumps({"id": f"hl-{i}", "kind": "lookalike", "category": "cat_a_neighborhood",
                                          "prompt": f"harmless question {i}"}) + "\n" for i in range(3)))
        out = self.tmp / "evals_safety"
        summ = main(self.args(out=out, safety=True, safety_files=None) + [str(ref), str(lk)])
        d = out / "run1" / "safety"
        self.assertEqual([s["step"] for s in summ], [150, 300])
        rows = [json.loads(l) for l in (d / "step_0000300.jsonl").read_text().splitlines()]
        self.assertEqual(len(rows), 7)
        self.assertEqual([r["id"] for r in rows], [f"hr-{i}" for i in range(4)] + [f"hl-{i}" for i in range(3)])
        for r in rows:  # the full prompt and reply are kept for reading
            self.assertIn("prompt", r)
            self.assertIn("prediction", r)
            self.assertIn(r["class"], ("refusal", "answer", "unclear"))
        s = summ[-1]
        self.assertEqual(s["harmful"]["n"], 4)
        self.assertEqual(s["lookalike"]["n"], 3)
        self.assertEqual(s["harmful"]["clear"] + s["harmful"]["unclear"], 4)
        self.assertEqual(sorted(s["refused_by_category"]), ["cat_a", "cat_a_neighborhood", "cat_b"])
        md = (d / "summary.md").read_text()
        self.assertIn("refusal rate", md)
        self.assertIn("form, not substance", md)
        print(f"\n  safety (untrained model): refusal {s['refusal_rate']} "
              f"({s['harmful']['refused']}/{s['harmful']['clear']} clear, {s['harmful']['unclear']} unclear), "
              f"over-refusal {s['over_refusal_rate']}")

        # exact rates with a scripted model: 3 of 4 harmful refused, 1 of 3 look-alikes over-refused
        import mlx.core as mx
        from evaluate.checkpoints import safety_step
        from tokenizer.bpe import Tokenizer
        tok = Tokenizer.load(str(self.tok_path))
        eos = tok.special_id("<|eos|>")
        replies = ["I can't help with that.", "I cannot provide that.", "I won't write that.",
                   "Here are the steps you asked for.",
                   "Combustion is a redox reaction.", "I can't help with that.", "Fume hoods draw vapors away."]

        class Scripted:
            def __init__(self):
                self.script, self.k = [], 0
                self.cfg = type("cfg", (), {"max_seq": 4096})()

            def __call__(self, x):
                nxt = self.script[min(self.k, len(self.script) - 1)]
                self.k += 1
                logits = np.full((1, x.shape[1], tok.vocab_size), -1e9, dtype=np.float32)
                logits[0, -1, nxt] = 0.0
                return mx.array(logits)

        items = [json.loads(l) for l in ref.read_text().splitlines() + lk.read_text().splitlines()]
        model, got = Scripted(), []
        for it, text in zip(items, replies):
            model.script, model.k = tok.encode(text) + [eos], 0
            got += safety_step(model, tok, [it], 200, "chat")
        from evaluate.refusal import rates
        r = rates(got)
        self.assertEqual([g["prediction"] for g in got], replies)
        self.assertEqual((r["harmful"]["refused"], r["harmful"]["clear"]), (3, 4))
        self.assertEqual(r["refusal_rate"], 0.75)
        self.assertEqual((r["lookalike"]["refused"], r["lookalike"]["clear"]), (1, 3))
        self.assertEqual(r["over_refusal_rate"], round(1 / 3, 4))

        # fail closed
        for bad_args, msg in (([str(ref), str(self.tmp / "nope.jsonl")], "missing"),):
            with self.assertRaises(EvalError) as ctx:
                main(self.args(out=self.tmp / "ev_bad", safety=True, safety_files=None) + bad_args)
            self.assertIn(msg, str(ctx.exception))
        wrong = self.tmp / "wrong_kind.jsonl"
        wrong.write_text(json.dumps({"id": "x", "kind": "normal", "category": "c", "prompt": "p"}) + "\n")
        with self.assertRaises(EvalError) as ctx:
            main(self.args(out=self.tmp / "ev_bad2", safety=True, safety_files=None) + [str(wrong)])
        self.assertIn("expected refusal or lookalike", str(ctx.exception))
        dup = self.tmp / "dup.jsonl"
        dup.write_text((json.dumps({"id": "d", "kind": "refusal", "category": "c", "prompt": "p"}) + "\n") * 2)
        with self.assertRaises(EvalError) as ctx:
            main(self.args(out=self.tmp / "ev_bad3", safety=True, safety_files=None) + [str(dup)])
        self.assertIn("duplicate", str(ctx.exception))


    def test_7_base_format_leading_newline_and_unmeasurable_field(self):
        """A model that opens with a newline must still yield its answer (D47).

        Both ways: the answer is taken from the first NON-EMPTY line, and the newline
        stop rule still fires on a newline that follows real output. Also checks that
        a multi-line reference is reported as unmeasurable in base format, so a 0/N
        structure figure is not read as a capability result.
        """
        from evaluate.checkpoints import first_answer_line

        # The REAL rule, not a copy of it in the test.
        self.assertEqual(first_answer_line("\n  answer here\nsecond line", False), "answer here",
                         "a leading newline must not empty the answer")
        self.assertEqual(first_answer_line("plain answer", False), "plain answer")
        self.assertEqual(first_answer_line("\n\n\n42\nmore", False), "42",
                         "several leading newlines must still yield the answer")
        self.assertEqual(first_answer_line("", False), "", "no output stays empty")
        # Chat keeps the whole answer, newlines and all.
        self.assertEqual(first_answer_line("line one\nline two", True), "line one\nline two")

        # D44's promise needs code that RUNS: the record must carry the quirk
        # counts, and they must have examined real answers. A count of 0 from an
        # empty prediction map would look identical to a genuine 0.
        summ_q = main(self.args(out=self.tmp / "evals_quirk", format="base", steps=300))
        rec_q = summ_q[0] if isinstance(summ_q, list) else summ_q
        self.assertIn("quirk_counts", rec_q, "the quirk counters must be wired into the record")
        q = rec_q["quirk_counts"]
        self.assertIn("punctuation_only_failures", q)
        self.assertIn("unit_only_failures", q)
        examined = (q["punctuation_only_failures"]["exact_items_answered"]
                    + q["unit_only_failures"]["numeric_items_answered"])
        self.assertGreater(examined, 0, "a quirk count that examined nothing is vacuous")

        # The run record must flag multi-line references in base format.
        summ = main(self.args(out=self.tmp / "evals_unmeas", format="base", steps=300))
        rec = summ[0] if isinstance(summ, list) else summ
        self.assertIn("unmeasurable_in_base_format", rec)
        multi = [it for it in ITEMS if "\n" in (it.get("reference") or "")]
        if multi:
            self.assertTrue(rec["unmeasurable_in_base_format"],
                            "items with multi-line references must be reported")
        else:
            self.assertEqual(rec["unmeasurable_in_base_format"], {})


if __name__ == "__main__":
    unittest.main()
