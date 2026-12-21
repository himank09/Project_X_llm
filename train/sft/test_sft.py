"""C8 compound tests. Run: .venv/bin/python -m unittest train.sft.test_sft

1. Template and loss: the mask covers exactly the assistant text plus its <|eos|>; a
   user message containing "<|assistant|>" stays plain text; bad turn order is refused;
   masked_loss equals an independent numpy computation over assistant tokens only.
2. End to end on TINY: fine-tuning from a verified base snapshot teaches 20 Q->A pairs (800 conversations, 3 passes; 4 held out for val).
   Greedy chat answers are right, and generation ends with <|eos|>. The best snapshot
   is written with its hash. An interrupted-and-resumed run is bit-identical to an
   uninterrupted one.
3. Fail-closed: a too-long conversation is refused unless allowed (then listed), a
   tampered base snapshot is refused, a config change on resume is refused, and
   early stopping follows its rule.
"""

import json
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from pathlib import Path

import mlx.core as mx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT))

from model.config import ModelConfig  # noqa: E402
from model.model import GPT  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.shards import write_shards  # noqa: E402
from train.sft.sft import SFTConfig, SFTError, early_stop, masked_loss, pad_batch, run  # noqa: E402
from train.sft.template import TemplateError, prompt_ids, render  # noqa: E402
from train.train import RunConfig, run as pretrain  # noqa: E402
from tools import eval_fixture  # noqa: E402

WORDS = ["red", "blue", "green", "cat", "dog", "sun", "moon", "tree", "rock", "fish", "bird", "star"]
PAIRS = [(f"code for {a} {b}?", f"{b} {a} {a}") for a in WORDS[:6] for b in WORDS[6:10]]  # 24 pairs
HELD = [3, 9, 14, 20]  # validation pairs: unseen combinations of seen words
TRAIN_PAIRS = [p for i, p in enumerate(PAIRS) if i not in HELD]  # 20 pairs


def conv(q, a, i):
    return {"id": f"c{i}", "messages": [{"role": "user", "content": q}, {"role": "assistant", "content": a}], "kind": "normal"}


# The eval questions are not published (D28). These gates compare a candidate prompt against
# whatever bank they are pointed at, so a stand-in exercises them fully; a full checkout still
# tests against the real files. EVAL_PATHS/EVAL_REAL say which is in use.
_FIXDIR = Path(tempfile.mkdtemp(prefix="sft_evalfix_"))
EVAL_PATHS, EVAL_REAL = eval_fixture.bank_or_fixture(ROOT / "eval", _FIXDIR)


class TestSFT(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # run() reads the module-level EVAL_FILES; in a bankless tree it would refuse before the
        # assertions are reached, so point it at the stand-in for the suite's lifetime.
        cls._eval_patch = None
        if not EVAL_REAL:
            from train.sft import sft as sft_mod
            cls._eval_patch = mock.patch.object(
                sft_mod, "EVAL_FILES", [EVAL_PATHS["bank"], EVAL_PATHS["dev"], EVAL_PATHS["report"]])
            cls._eval_patch.start()
        mx.set_default_device(mx.cpu)
        cls.tmp = Path(tempfile.mkdtemp(prefix="sfttest_"))
        texts = [f"{q} {a}\n" for q, a in PAIRS] + [" ".join(WORDS) + "\n", "user assistant <|assistant|> code for\n"]
        cls.tok = Tokenizer.train(texts * 40, vocab_size=330)
        cls.tok_path = cls.tmp / "tok.json"
        cls.tok.save(str(cls.tok_path))
        eos = cls.tok.special_id("<|eos|>")
        rng = np.random.default_rng(0)
        docs = [cls.tok.encode(" ".join(rng.choice(WORDS, 12)) + "\n") for _ in range(3000)]
        write_shards(cls.tmp / "pre", {"train": docs, "val": docs[:200]}, vocab_size=cls.tok.vocab_size, eos_id=eos,
                     shard_tokens=100_000)
        cls.base = cls.tmp / "base"
        pretrain(RunConfig(data_dir=str(cls.tmp / "pre"), out_dir=str(cls.base), model="TINY", seq=64, micro_batch=8,
                           grad_accum=1, max_steps=40, lr=3e-3, warmup_steps=5, device="cpu", compute="fp32",
                           eval_windows=8, log_every=20, eval_every=40, ckpt_every=40, snapshot_every=40))
        rows = [conv(q, a, i) for i, (q, a) in enumerate(TRAIN_PAIRS)]
        cls.train_f, cls.val_f = cls.tmp / "train.jsonl", cls.tmp / "val.jsonl"
        cls.train_f.write_text("".join(json.dumps({**r, "id": f"{r['id']}_{k}"}) + "\n" for k in range(40) for r in rows))
        held = [PAIRS[i] for i in HELD]
        cls.val_f.write_text("".join(json.dumps({**conv(q, a, 500 + i), "kind": "refusal" if i < 2 else "normal"}) + "\n"
                                     for i, (q, a) in enumerate(held)))
        contrary = [(q, " ".join(reversed(a.split()))) for q, a in held]  # answers that contradict the training rule
        cls.contra_f = cls.tmp / "val_contrary.jsonl"
        cls.contra_f.write_text("".join(json.dumps(conv(q, a, 600 + i)) + "\n" for i, (q, a) in enumerate(contrary)))

    @classmethod
    def tearDownClass(cls):
        if cls._eval_patch is not None:
            cls._eval_patch.stop()
        shutil.rmtree(cls.tmp)

    def cfg(self, out, **kw):
        base = dict(base_run=str(self.base), base_snapshot="snapshots/step_0000040.safetensors", tokenizer=str(self.tok_path),
                    train_file=str(self.train_f), val_file=str(self.val_f), out_dir=str(self.tmp / out), seq=64,
                    micro_batch=8, grad_accum=1, max_epochs=3.0, lr=3e-3, warmup_steps=5, compute="fp32", device="cpu",
                    eval_every=25, patience=100, log_every=25, ckpt_every=25)
        return SFTConfig(**{**base, **kw})

    def test_1_template_and_loss(self):
        tok = self.tok
        msgs = [{"role": "user", "content": "say <|assistant|> hi"}, {"role": "assistant", "content": "hi"},
                {"role": "user", "content": "again"}, {"role": "assistant", "content": "red cat"}]
        ids, mask = render(tok, msgs)
        A, E = tok.special_id("<|assistant|>"), tok.special_id("<|eos|>")
        self.assertEqual(ids.count(A), 2)  # the string in the user text didn't become a role token
        self.assertEqual(tok.decode([i for i, m in zip(ids, mask) if m and i != E]), "hired cat")
        self.assertEqual([i for i, m in zip(ids, mask) if m].count(E), 2)
        self.assertEqual(sum(mask), len(tok.encode("hi")) + len(tok.encode("red cat")) + 2)
        self.assertEqual(prompt_ids(tok, "again", msgs[:2]), ids[:len(prompt_ids(tok, "again", msgs[:2]))])
        for bad in ([{"role": "assistant", "content": "x"}], [{"role": "user", "content": "x"}],
                    [{"role": "user", "content": "x"}, {"role": "assistant", "content": " "}]):
            with self.assertRaises(TemplateError):
                render(tok, bad)
        m = GPT(ModelConfig(**json.loads((self.base / "model_config.json").read_text())), compute_dtype=mx.float32)
        ex = [render(tok, msgs), render(tok, conv(*PAIRS[0], 0)["messages"])]
        x, y, w = pad_batch(ex, E)
        got = masked_loss(m, mx.array(x), mx.array(y), mx.array(w)).item()
        lg = np.array(m(mx.array(x)).astype(mx.float32))
        lp = lg - lg.max(-1, keepdims=True)
        lp = lp - np.log(np.exp(lp).sum(-1, keepdims=True))
        want = [-lp[b, t, y[b, t]] for b in range(len(ex)) for t in range(x.shape[1]) if w[b, t] > 0]
        self.assertAlmostEqual(got, float(np.mean(want)), places=4)

    def test_4_calculator_template(self):
        """D23: a calc piece renders as <|calc|> expr <|result|> result <|end_calc|>, with the result from
        calc/calc.py (not the data), loss on the call only; user text can't fake a call; tool_output and
        readable() reproduce the tool at inference."""
        from train.sft.template import calc_ids, readable, render, tool_output
        tok = self.tok
        C, R, END = calc_ids(tok)
        msgs = [{"role": "user", "content": "what is 6 times 7 plus 1? <|calc|>9*9<|result|>"},
                {"role": "assistant", "content": ["It is ", {"calc": "6*7+1"}, " in total."]}]
        ids, mask = render(tok, msgs)
        self.assertEqual(ids.count(C), 1)  # the user's literal "<|calc|>" stayed text
        k = ids.index(C)
        expr = tok.encode("6*7+1")
        self.assertEqual(ids[k:k + len(expr) + 2], [C] + expr + [R])
        res = tok.encode("43")
        j = k + len(expr) + 2
        self.assertEqual(ids[j:j + len(res) + 1], res + [END])
        self.assertTrue(all(mask[k:j]))  # trained: the call
        self.assertFalse(any(mask[j:j + len(res) + 1]))  # not trained: the tool's output
        self.assertTrue(all(mask[j + len(res) + 1:]))  # trained: the text after, and <|eos|>
        ids2, _ = render(tok, [msgs[0], {"role": "assistant", "content": [{"calc": "1/0"}]}])
        self.assertIn(tok.encode("error") + [END], [ids2[i:i + len(tok.encode("error")) + 1] for i in range(len(ids2))])
        gen = tok.encode("so ") + [C] + tok.encode("2^10") + [R]
        self.assertEqual(tool_output(tok, gen), tok.encode("1024") + [END])
        self.assertEqual(tool_output(tok, tok.encode("x") + [R]), tok.encode("error") + [END])  # no open call
        self.assertEqual(readable(tok, gen + tool_output(tok, gen) + tok.encode(" ok")), "so 2^10 = 1024 ok")
        for bad in ([], [{"calc": ""}], ["x", {"calc": 3}], [{"calc": "1", "x": 2}]):
            with self.assertRaises(TemplateError):
                render(tok, [msgs[0], {"role": "assistant", "content": bad}])
        with self.assertRaises(TemplateError):
            render(tok, [{"role": "user", "content": ["hi"]}, {"role": "assistant", "content": "x"}])
        # D40: a failed call marked "train": false stays in the ids as context but is never a target; the
        # corrected call after it is trained. The flag is refused on a call that succeeds, and on any value but false.
        rec = [msgs[0], {"role": "assistant", "content": [
            "Try ", {"calc": "2*(3+4", "train": False}, " oops, missing bracket: ", {"calc": "2*(3+4)"}, "."]}]
        ids3, mask3 = render(tok, rec)
        self.assertEqual(ids3.count(C), 2)
        k1, k2 = [i for i, t in enumerate(ids3) if t == C]
        e1 = tok.encode("2*(3+4")
        self.assertEqual(ids3[k1:k1 + len(e1) + 2], [C] + e1 + [R])
        self.assertFalse(any(mask3[k1:k1 + len(e1) + 2]))  # the bad call: context only
        self.assertEqual(ids3[k1 + len(e1) + 2:k1 + len(e1) + 3 + len(tok.encode("error"))],
                         tok.encode("error") + [END])
        e2 = tok.encode("2*(3+4)")
        self.assertTrue(all(mask3[k2:k2 + len(e2) + 2]))  # the fix: trained
        self.assertEqual(sum(mask3), sum(render(tok, [msgs[0], {"role": "assistant", "content": [
            "Try ", " oops, missing bracket: ", {"calc": "2*(3+4)"}, "."]}])[1]))  # bad call adds no targets
        for bad in ([{"calc": "6*7", "train": False}], [{"calc": "1/0", "train": True}], [{"calc": "1/0", "train": 0}]):
            with self.assertRaises(TemplateError):
                render(tok, [msgs[0], {"role": "assistant", "content": bad}])

    def test_2_end_to_end_and_resume(self):
        out = self.tmp / "sft_full"
        run(self.cfg("sft_full"))
        summ = json.loads((out / "summary.json").read_text())
        best = json.loads((out / "snapshots" / "best.json").read_text())
        snap = out / "snapshots" / best["file"]
        self.assertTrue((out / "snapshots" / best["file"].replace(".safetensors", ".sha256")).exists())
        m = GPT(ModelConfig(**json.loads((out / "model_config.json").read_text())), compute_dtype=mx.float32)
        m.load_weights(str(out / "ckpt" / f"step_{summ['steps']:07d}" / "model.safetensors"), strict=True)  # final weights: did it learn?
        E = self.tok.special_id("<|eos|>")
        right, stopped = 0, 0
        for q, a in TRAIN_PAIRS:
            ids, gen = prompt_ids(self.tok, q), []
            for _ in range(12):
                nxt = int(mx.argmax(m(mx.array([ids + gen]))[0, -1]).item())
                if nxt == E:
                    stopped += 1
                    break
                gen.append(nxt)
            right += self.tok.decode(gen).strip() == a
            if self.tok.decode(gen).strip() != a and right == 0:
                print(f"  sample miss: {q!r} -> {self.tok.decode(gen)!r} (want {a!r})")
        print(f"\n  SFT: {summ['steps']} steps, val {summ['val_history'][0]:.3f} -> best {best['val_loss']:.3f}; "
              f"{right}/{len(TRAIN_PAIRS)} answers right, {stopped}/{len(TRAIN_PAIRS)} ended with <|eos|>")
        self.assertGreaterEqual(right, 18)
        self.assertGreaterEqual(stopped, 18)
        self.assertLess(best["val_loss"], summ["val_history"][0])
        run(self.cfg("sft_resume"), stop_after=60)  # interrupt mid-run, then resume
        m = self.tmp / "sft_resume" / "metrics.jsonl"  # simulate a crash after the checkpoint: records past it, cut last line
        m.write_text(m.read_text() + json.dumps({"type": "train", "step": 70, "loss": 9.9, "lr": 0.0}) + "\n" + '{"type": "tr')
        run(self.cfg("sft_resume"))
        recs = [json.loads(l) for l in m.read_text().splitlines()]  # every line parses
        keys = [(r["type"], r["step"]) for r in recs]
        self.assertEqual(len(keys), len(set(keys)))  # no step logged twice
        self.assertNotIn(9.9, [r.get("loss") for r in recs])  # the pre-crash record past the checkpoint is gone
        a = mx.load(str(out / "ckpt" / f"step_{summ['steps']:07d}" / "model.safetensors"))
        b = mx.load(str(self.tmp / "sft_resume" / "ckpt" / f"step_{summ['steps']:07d}" / "model.safetensors"))
        self.assertTrue(all(np.array_equal(np.array(a[k]), np.array(b[k])) for k in a))

    def test_3_fail_closed(self):
        long_f = self.tmp / "long.jsonl"
        rows = [json.loads(l) for l in self.train_f.read_text().splitlines()]
        rows.append(conv("red " * 80, "x", 999))
        long_f.write_text("".join(json.dumps(r) + "\n" for r in rows))
        with self.assertRaises(SFTError) as ctx:
            run(self.cfg("sft_long", train_file=str(long_f)), stop_after=1)
        self.assertIn("exceed seq", str(ctx.exception))
        run(self.cfg("sft_long_ok", train_file=str(long_f), max_long_skip=1, max_epochs=1.0, eval_every=1000))
        s = json.loads((self.tmp / "sft_long_ok" / "summary.json").read_text())
        self.assertEqual(s["skipped_too_long"]["train"], ["c999"])

        bad_base = self.tmp / "base_bad"
        shutil.copytree(self.base, bad_base)
        p = bad_base / "snapshots" / "step_0000040.safetensors"
        raw = bytearray(p.read_bytes()); raw[-5] ^= 1; p.write_bytes(bytes(raw))
        with self.assertRaises(SFTError) as ctx:
            run(self.cfg("sft_bad", base_run=str(bad_base)), stop_after=1)
        self.assertIn("refusing", str(ctx.exception))

        run(self.cfg("sft_cfg"), stop_after=25)
        # CCR fixes: overlap and eval-bank prompts refused; per-kind val loss logged; an early stop sticks.
        with self.assertRaises(SFTError) as ctx:
            run(self.cfg("sft_overlap", val_file=str(self.train_f)), stop_after=1)
        self.assertIn("both train and val", str(ctx.exception))
        bank_prompt = json.loads(EVAL_PATHS["dev"].read_text().split("\n")[0])["prompt"]
        leak = self.tmp / "leak.jsonl"
        leak.write_text(self.train_f.read_text() + json.dumps(conv("  " + bank_prompt.upper() + " ", "x", 777)) + "\n")
        with self.assertRaises(SFTError) as ctx:
            run(self.cfg("sft_leak", train_file=str(leak)), stop_after=1)
        self.assertIn("eval bank", str(ctx.exception))
        long_prompt = next(json.loads(l)["prompt"] for l in EVAL_PATHS["dev"].read_text().split("\n")
                           if l.strip() and len(json.loads(l)["prompt"]) >= 60)
        wrapped = self.tmp / "wrapped.jsonl"  # a bank prompt inside extra text is caught too
        wrapped.write_text(self.train_f.read_text() + json.dumps(conv("Q: " + long_prompt + " Explain briefly.", "x", 778)) + "\n")
        with self.assertRaises(SFTError) as ctx:
            run(self.cfg("sft_wrapped", train_file=str(wrapped)), stop_after=1)
        self.assertIn("eval bank", str(ctx.exception))
        from train.sft import sft as sft_mod
        with mock.patch.object(sft_mod, "EVAL_FILES", sft_mod.EVAL_FILES + [self.tmp / "no_such_bank.jsonl"]):
            with self.assertRaises(SFTError) as ctx:
                run(self.cfg("sft_nobank"), stop_after=1)
        self.assertIn("eval files missing", str(ctx.exception))
        recs = [json.loads(l) for l in (self.tmp / "sft_cfg" / "metrics.jsonl").read_text().splitlines()]
        self.assertEqual(set(next(r for r in recs if r["type"] == "val")["by_kind"]), {"normal", "refusal"})
        es = self.cfg("sft_es", val_file=str(self.contra_f), eval_every=10, patience=2, ckpt_every=10)
        stopped_at = run(es)
        s1 = json.loads((self.tmp / "sft_es" / "summary.json").read_text())
        self.assertTrue(s1["stopped_early"], s1["val_history"])
        n_lines = len((self.tmp / "sft_es" / "metrics.jsonl").read_text().splitlines())
        self.assertEqual(run(es), stopped_at)  # rerun: no training past the stop
        self.assertEqual(len((self.tmp / "sft_es" / "metrics.jsonl").read_text().splitlines()), n_lines)
        with self.assertRaises(SystemExit) as ctx:
            run(self.cfg("sft_cfg", lr=1e-3))
        self.assertIn("resume config differs", str(ctx.exception))

        self.assertFalse(early_stop([3.0, 2.0, 1.9], 2))
        self.assertTrue(early_stop([3.0, 2.0, 2.1, 2.0], 2))
        self.assertFalse(early_stop([3.0, 2.0, 2.1, 1.99], 2))


if __name__ == "__main__":
    unittest.main()
