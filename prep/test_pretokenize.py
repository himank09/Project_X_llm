"""C4 compound tests on a synthetic C1-shaped fixture.
Run: .venv/bin/python -m unittest prep.test_pretokenize

1. End to end: shards verify, every source lands within one document of its target
   (OpenStax repeated per the mix), train and val are disjoint, decoded tokens equal the
   source text, the val prefix is a mix, and C6's loader reads the output.
2. Determinism and resume: a run stopped after encoding and resumed, and a run with
   a different worker count, give byte-identical shards. Changed settings and
   overwriting an existing output are refused.
3. Fail-closed: a shortfall stops the run (and is recorded when explicitly accepted),
   the tokenizer sample never includes val documents, and duplicate IDs or a
   missing source stop the run.
"""

import gzip
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from prep.pretokenize import C4, main  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.data import TrainBatches  # noqa: E402
from train.shards import open_shards  # noqa: E402
from tools import eval_fixture  # noqa: E402

MIX = ROOT / "prep" / "mix_d7.json"
# The eval questions are not published (D28), so a clean clone has none. The bank-pin gate
# records the hash of whatever bank it is pinned to, so a stand-in exercises it completely.
_FIXTURE_DIR = Path(tempfile.mkdtemp(prefix="c4_evalfix_"))
EVAL_FILES_REAL = (ROOT / "eval" / "bank.jsonl").exists()
EVAL_BANK = (ROOT / "eval" / "bank.jsonl") if EVAL_FILES_REAL else eval_fixture.write_bank(_FIXTURE_DIR)["bank"]
SOURCES = ["fineweb_edu", "cosmopedia_v2", "finemath", "stack_edu", "wikipedia", "openstax"]


def make_fixture(root, docs_per_part=150, dup=False):
    rng = np.random.default_rng(0)
    texts = {}
    for si, s in enumerate(SOURCES):
        words = [f"{s[:3]}{w}" for w in ("alpha beta gamma delta force energy matrix integral "
                 "def return class import vector theorem proof wave mass").split()] + \
                ["the", "of", "and", "is", "=", "x", "+", "2"]
        for split, nparts in (("train", 2), ("val", 1)):
            d = root / s / split
            d.mkdir(parents=True)
            for p in range(nparts):
                lines = []
                for i in range(docs_per_part if split == "train" else 40):
                    doc_id = f"{s}:{split}{p}_{i}"
                    n = int(rng.integers(20, 120))
                    text = " ".join(words[j] for j in rng.zipf(1.5, n) % len(words)) + f" ({i})"
                    texts[doc_id] = text
                    lines.append(json.dumps({"id": doc_id, "source": s, "text": text, "meta": {}}))
                if dup and s == "wikipedia" and split == "train" and p == 1:
                    lines.append(json.dumps({"id": f"{s}:train0_0", "source": s, "text": "dup", "meta": {}}))
                with gzip.open(d / f"part-{p:05d}.jsonl.gz", "wt", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
    return texts


def args(clean, out, **kw):
    a = ["--clean", str(clean), "--out", str(out), "--mix", str(MIX), "--total-tokens", "40000",
         "--val-tokens", "4000", "--vocab-size", "400", "--tok-sample-mb", "0.2", "--workers", "2"]
    kw.setdefault("eval_bank", EVAL_BANK)
    if not kw.pop("pinned_bank", False):
        a.append("--allow-unpinned-bank")  # fixture has no C1 manifest
    for k, v in kw.items():
        flag = "--" + k.replace("_", "-")
        a += [flag] if v is True else [flag, str(v)]
    return a


class TestC4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="c4test_"))
        cls.clean = cls.tmp / "clean"
        cls.texts = make_fixture(cls.clean)
        cls.out = cls.tmp / "shards_a"
        cls.report = main(args(cls.clean, cls.out))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_1_end_to_end(self):
        man, train_maps = open_shards(self.out, "train")
        _, val_maps = open_shards(self.out, "val")
        tok = Tokenizer.load(str(self.out / "tokenizer.json"))
        self.assertEqual(man["vocab_size"], tok.vocab_size)
        self.assertEqual(man["eos_id"], tok.special_id("<|eos|>"))
        mix = json.loads(MIX.read_text())["sources"]
        max_doc = max(len(tok.encode(t)) + 1 for t in self.texts.values())
        for s, r in self.report["sources"].items():
            tr = r["train"]
            self.assertGreaterEqual(tr["actual_tokens"], tr["target_tokens"] - 1, s)
            self.assertLessEqual(tr["actual_tokens"] - tr["target_tokens"], max_doc * mix[s]["passes"] + 1, s)
            self.assertEqual(tr["actual_tokens"], tr["unique_tokens"] * mix[s]["passes"])
        print("\n  train share actual: " + ", ".join(f"{s} {r['train']['share_actual']}" for s, r in self.report["sources"].items()))

        def docs(maps):
            arr = np.concatenate([np.asarray(m) for m in maps])
            cuts = np.flatnonzero(arr == man["eos_id"])
            return [arr[a + 1 if i else 0:b] for i, (a, b) in enumerate(zip(np.r_[-1, cuts[:-1]], cuts))]

        by_text = {t: k for k, t in self.texts.items()}
        train_docs = [tok.decode(d.tolist()) for d in docs(train_maps)]
        val_docs = [tok.decode(d.tolist()) for d in docs(val_maps)]
        self.assertTrue(all(t in by_text for t in train_docs + val_docs))  # exact round trip
        train_ids = {by_text[t] for t in train_docs}
        val_ids = {by_text[t] for t in val_docs}
        self.assertFalse(train_ids & val_ids)
        self.assertTrue(all(":val" in i for i in val_ids) and all(":train" in i for i in train_ids))
        self.assertGreaterEqual(len({by_text[t].split(":")[0] for t in val_docs[:30]}), 4)  # val prefix is a mix
        # per-document val sources recorded in write order (CCR M10): source and length match the actual docs
        vd = man["val_docs"]
        self.assertEqual(len(vd), len(val_docs))
        self.assertEqual([man["val_sources"][k] for k, _ in vd], [by_text[t].split(":")[0] for t in val_docs])
        self.assertEqual([n for _, n in vd], [len(d) + 1 for d in docs(val_maps)])
        self.assertTrue(all(man["val_bytes_per_token"][s] for s in man["val_sources"]))
        n_os = sum(1 for t in train_docs if by_text[t].startswith("openstax"))
        os_passes = mix["openstax"]["passes"]
        self.assertGreater(os_passes, 1)  # the test needs a repeated source
        self.assertEqual(n_os, os_passes * self.report["sources"]["openstax"]["train"]["docs_selected"])

        spans = man["train_spans"]
        self.assertEqual(spans[-1]["end"], sum(len(m) for m in train_maps))
        self.assertEqual([x["start"] for x in spans[1:]], [x["end"] for x in spans[:-1]])
        arr = np.concatenate([np.asarray(m) for m in train_maps])
        os_spans = [x for x in spans if x["source"] == "openstax"]
        self.assertEqual(len(os_spans), os_passes)
        for later in os_spans[1:]:  # every repeat pass is identical to the first
            self.assertTrue(np.array_equal(arr[os_spans[0]["start"]:os_spans[0]["end"]], arr[later["start"]:later["end"]]))
        for x in spans:  # each span starts at a document boundary and ends with EOS
            self.assertEqual(arr[x["end"] - 1], man["eos_id"])
            self.assertTrue(x["start"] == 0 or arr[x["start"] - 1] == man["eos_id"])
            self.assertIn(by_text[tok.decode(arr[x["start"]:x["end"]][:np.argmax(arr[x["start"]:x["end"]] == man["eos_id"])].tolist())].split(":")[0], (x["source"],))

        b = TrainBatches(self.out, 32, 4, seed=0).get(0)
        self.assertEqual(b.shape, (4, 33))

    def test_2_determinism_and_resume(self):
        out_b = self.tmp / "shards_b"
        self.assertIsNone(main(args(self.clean, out_b, stop_after="encode")))
        main(args(self.clean, out_b))
        out_c = self.tmp / "shards_c"
        main(args(self.clean, out_c, workers=1))
        shas = lambda o: [s["sha256"] for s in json.loads((o / "manifest.json").read_text())["shards"]]
        self.assertEqual(shas(self.out), shas(out_b))
        self.assertEqual(shas(self.out), shas(out_c))
        out_d = self.tmp / "shards_d"  # an unfinished run: resuming it with other settings is refused
        main(args(self.clean, out_d, stop_after="scan"))
        with self.assertRaises(SystemExit) as ctx:
            main(args(self.clean, out_d, seed=5))
        self.assertIn("different settings", str(ctx.exception))
        with self.assertRaises(SystemExit) as ctx:
            main(args(self.clean, out_b))
        self.assertIn("already exists", str(ctx.exception))
        user_dir = self.tmp / "out_user.tmp"
        user_dir.mkdir(); (user_dir / "keep.txt").write_text("user file")
        with self.assertRaises(SystemExit) as ctx:
            main(args(self.clean, self.tmp / "out_user"))
        self.assertIn("rook_staging", str(ctx.exception))
        self.assertTrue((user_dir / "keep.txt").exists())

    def test_3_fail_closed(self):
        # Eval bank pin (CCR finding): a bank change after planning is refused, the shard manifest records the
        # bank hash, and a bank that differs from the one C1 recorded is refused.
        import hashlib
        bank = Path(EVAL_BANK).read_bytes()
        self.assertEqual(json.loads((self.out / "manifest.json").read_text())["eval_bank_sha256"], hashlib.sha256(bank).hexdigest())
        other = self.tmp / "bank_edited.jsonl"
        other.write_bytes(bank + b"\n")
        main(args(self.clean, self.tmp / "bank_chk", stop_after="scan"))
        with self.assertRaises(SystemExit) as ctx:
            main(args(self.clean, self.tmp / "bank_chk", stop_after="scan", eval_bank=other))
        self.assertIn("different settings", str(ctx.exception))
        c1 = self.clean.parent / "MANIFEST.json"
        with self.assertRaises(SystemExit) as ctx:  # no C1 manifest and no test flag: refused
            main(args(self.clean, self.tmp / "bank_unpinned", stop_after="scan", pinned_bank=True))
        self.assertIn("allow-unpinned-bank", str(ctx.exception))
        c1.write_text(json.dumps({"eval_bank_sha256": hashlib.sha256(bank).hexdigest()}))
        try:
            main(args(self.clean, self.tmp / "bank_ok", stop_after="scan", pinned_bank=True))
            with self.assertRaises(SystemExit) as ctx:
                main(args(self.clean, self.tmp / "bank_bad", stop_after="scan", eval_bank=other, pinned_bank=True))
            self.assertIn("rerun C1", str(ctx.exception))
        finally:
            c1.unlink()
        with self.assertRaises(SystemExit) as ctx:
            main(args(self.clean, self.tmp / "short", total_tokens=10_000_000))
        self.assertIn("short of target", str(ctx.exception))
        rep = main(args(self.clean, self.tmp / "short_ok", total_tokens=10_000_000, allow_shortfall=True))
        man = json.loads((self.tmp / "short_ok" / "manifest.json").read_text())
        self.assertTrue(rep["shortfall_accepted"] and man["shortfall_accepted"])

        import argparse
        c = C4(argparse.Namespace(clean=str(self.clean), out=str(self.tmp / "sample_chk"), mix=str(MIX),
                                  total_tokens=40000, val_tokens=4000, vocab_size=400, tok_sample_mb=0.2,
                                  workers=2, seed=0, allow_shortfall=False, stop_after=None, allow_unpinned_bank=True,
                              eval_bank=str(EVAL_BANK)))
        c.plan(); c.scan(); c.tokenizer()
        self.assertTrue(c.tok_sample_ids)
        self.assertTrue(all(":train" in i for i in c.tok_sample_ids))

        dup = self.tmp / "dup_clean"
        make_fixture(dup, dup=True)
        with self.assertRaises(SystemExit) as ctx:
            main(args(dup, self.tmp / "dup_out"))
        self.assertIn("duplicate", str(ctx.exception))
        shutil.rmtree(dup / "finemath")
        with self.assertRaises(SystemExit) as ctx:
            main(args(dup, self.tmp / "missing_out"))
        self.assertIn("no input parts", str(ctx.exception))

    def test_4_drop_filter(self):
        """D27: docs matching the filter in its sources are dropped from every stage, counted, and recorded;
        the same text in an unlisted source is kept; the real filter file loads."""
        clean = self.tmp / "flt_clean"
        texts = make_fixture(clean)
        spam = {}
        for s, split in (("fineweb_edu", "train"), ("finemath", "val"), ("cosmopedia_v2", "train")):
            f = clean / s / split / "part-00000.jsonl.gz"
            lines = gzip.open(f, "rt", encoding="utf-8").read().splitlines()
            for i, line in enumerate(lines[:6]):  # first docs: low ids, and every doc of these sources is a candidate
                d = json.loads(line)
                d["text"] = d["text"] + (" Order from our Essay Writing Service today" if i % 2 else " 数学代写服务")
                spam[d["id"]] = d["text"]; texts[d["id"]] = d["text"]
                lines[i] = json.dumps(d)
            with gzip.open(f, "wt", encoding="utf-8") as g:
                g.write("\n".join(lines) + "\n")
        flt = self.tmp / "flt.json"
        flt.write_text(json.dumps({"name": "t", "sources": ["fineweb_edu", "finemath"],
                                   "pattern": json.loads((ROOT / "prep" / "drop_d27.json").read_text())["pattern"]}))
        out = self.tmp / "flt_out"
        rep = main(args(clean, out, drop_filter=flt, total_tokens=20000))
        self.assertEqual(rep["sources"]["fineweb_edu"]["train"]["docs_dropped_filter"], 6)
        self.assertEqual(rep["sources"]["finemath"]["val"]["docs_dropped_filter"], 6)
        self.assertEqual(rep["sources"]["cosmopedia_v2"]["train"]["docs_dropped_filter"], 0)
        self.assertEqual(sum(r[sp]["docs_dropped_filter"] for r in rep["sources"].values() for sp in ("train", "val")), 12)
        man, train_maps = open_shards(out, "train")
        _, val_maps = open_shards(out, "val")
        self.assertEqual(man["doc_filter"]["sources"], ["finemath", "fineweb_edu"])
        self.assertEqual(rep["doc_filter"], man["doc_filter"])
        tok = Tokenizer.load(str(out / "tokenizer.json"))
        arr = np.concatenate([np.asarray(m) for m in list(train_maps) + list(val_maps)])
        cuts = np.flatnonzero(arr == man["eos_id"])
        got = {tok.decode(arr[a + 1:b].tolist()) for a, b in zip(np.r_[-1, cuts[:-1]], cuts)}
        kept_spam = {k for k, t in spam.items() if t in got}
        self.assertFalse({k for k in kept_spam if not k.startswith("cosmopedia_v2")})  # filtered sources: none survive
        self.assertTrue(all(t in set(texts.values()) for t in got))
        # the unfiltered control: the same run without the filter keeps fineweb spam docs
        rep0 = main(args(clean, self.tmp / "flt_out0", total_tokens=20000))
        self.assertEqual(rep0["sources"]["fineweb_edu"]["train"]["docs_dropped_filter"], 0)
        m0, tm0 = open_shards(self.tmp / "flt_out0", "train")
        a0 = np.concatenate([np.asarray(m) for m in tm0]); c0 = np.flatnonzero(a0 == m0["eos_id"])
        got0 = {Tokenizer.load(str(self.tmp / "flt_out0" / "tokenizer.json")).decode(a0[x + 1:y].tolist())
                for x, y in zip(np.r_[-1, c0[:-1]], c0)}
        self.assertTrue(any(spam[k] in got0 for k in spam if k.startswith("fineweb_edu")))  # control really had spam
        # bad filter files fail closed
        for bad in ({"name": "b", "sources": ["nope"], "pattern": "x"}, {"name": "b", "sources": [], "pattern": "x"},
                    {"name": "b", "sources": ["finemath"], "pattern": ""}):
            flt.write_text(json.dumps(bad))
            with self.assertRaises(SystemExit):
                main(args(clean, self.tmp / "flt_bad", drop_filter=flt, stop_after="scan"))


if __name__ == "__main__":
    unittest.main()
