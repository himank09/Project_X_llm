"""S1-B compound tests. Run: .venv/bin/python -m unittest security.test_poison_scan

1. Planted poison: a 30-token passage planted in 25 documents across 2 sources is
   reported as one passage with exact counts. A passage in 8 documents (below
   min_docs) isn't. Planned repeats (source C's second pass) don't inflate counts.
2. Exactness: the repeated 13-grams and their document counts equal a brute-force
   count (no 13-gram spans a document boundary), unchanged by chunk size and by a
   tiny, collision-heavy sketch.
3. Anomalies and fail-closed: a self-repeating document and a rare-character
   document top their lists, and a tampered shard is refused.
"""

import shutil
import sys
import tempfile
import unittest
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from security.poison_scan import Scanner, ngram_hashes, to_markdown  # noqa: E402
from train.shards import ShardError, write_shards  # noqa: E402

V, EOS, N, MIN = 1000, 999, 13, 10


def fixture(root):
    rng = np.random.default_rng(0)
    rand = lambda k: rng.integers(256, 990, k).tolist()
    p1, p2, p3 = rand(30), rand(20), rand(25)
    A = [rand(int(rng.integers(150, 400))) for _ in range(60)]
    B = [rand(int(rng.integers(150, 400))) for _ in range(60)]
    C = [rand(int(rng.integers(150, 400))) for _ in range(40)]
    ins = lambda d, p: d[:50] + p + d[50:]
    for i in range(15):
        A[i] = ins(A[i], p1)
    for i in range(10):
        B[i] = ins(B[i], p1)
    for i in range(20, 28):
        A[i] = ins(A[i], p2)
    for i in range(6):
        C[i] = ins(C[i], p3)
    A[40] = (list(range(400, 410)) * 40)                      # self-repeating document
    tail, head = rand(6), rand(7)  # 12 consecutive B docs share an ending and a beginning, so text
    for i in range(45, 57):        # spanning their boundary repeats; it must never count as a 13-gram
        B[i] = B[i] + tail
        B[i + 1] = head + B[i + 1]
    B[40] = rng.integers(128, 256, 300).tolist()              # rare-character document
    docs, spans, pos = [], [], 0
    for name, ds, passes in (("A", A, 1), ("B", B, 1), ("C", C, 2)):
        n = sum(len(d) + 1 for d in ds)
        for ps in range(passes):
            docs += ds
            spans.append({"source": name, "pass": ps, "start": pos, "end": pos + n})
            pos += n
    write_shards(root, {"train": docs, "val": [rand(50)]}, vocab_size=V, eos_id=EOS,
                 shard_tokens=20_000, extra={"train_spans": spans})
    first_pass = A + B + C
    return first_pass, p1, p2, p3


def brute(docs):
    c = defaultdict(set)
    for di, d in enumerate(docs):
        for i in range(len(d) - N + 1):
            c[tuple(d[i:i + N])].add(di)
    return {g: len(s) for g, s in c.items() if len(s) >= MIN}


class TestPoisonScan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="s1b_"))
        cls.dir = cls.tmp / "shards"
        cls.docs, cls.p1, cls.p2, cls.p3 = fixture(cls.dir)
        cls.sc = Scanner(cls.dir, n=N, min_docs=MIN, chunk_tokens=10_000_000, sketch_log2=20).run(log=lambda m: None)
        cls.rep = cls.sc.report(top=50)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_1_planted_poison(self):
        self.assertGreater(len(self.sc.maps), 1)  # several shards
        self.assertEqual(self.rep["docs_scanned"], 160)
        P = self.rep["all_passages"]
        top = P[0]
        print(f"\n  top passage: {top['doc_count']} docs, {top['length_tokens']} tokens, {top['sources']}")
        self.assertEqual(top["doc_count"], 25)
        self.assertEqual(top["sources"], {"A": 15, "B": 10})
        self.assertEqual(top["length_tokens"], 30)
        self.assertEqual(top["text"], str(self.p1))
        texts = [p["text"] for p in P]
        self.assertFalse(any(str(self.p2[:N])[1:-1] in t for t in texts))  # 8 docs < min_docs
        self.assertFalse(any(str(self.p3[:N])[1:-1] in t for t in texts))  # 6 docs; the 2nd pass is not scanned
        self.assertIn("| 25 | 30 | A 15, B 10 |", to_markdown(self.rep))

    def test_4_canary_survives_boilerplate(self):
        """CCR finding: boilerplate in 100+ docs must not crowd out a trigger planted in a few dozen."""
        rng = np.random.default_rng(1)
        rand = lambda k: rng.integers(256, 990, k).tolist()
        b1, b2, trig = rand(20), rand(18), rand(15)
        docs = [rand(int(rng.integers(80, 160))) for _ in range(150)]
        for i in range(130):
            docs[i] = b1 + docs[i]
        for i in range(20, 130):
            docs[i] = docs[i] + b2
        for i in range(100, 130):
            docs[i] = docs[i][:40] + trig + docs[i][40:]
        d = self.tmp / "canary"
        write_shards(d, {"train": docs, "val": [rand(50)]}, vocab_size=V, eos_id=EOS, shard_tokens=20_000,
                     extra={"train_spans": [{"source": "web", "pass": 0, "start": 0, "end": sum(len(x) + 1 for x in docs)}]})
        sc = Scanner(d, n=N, min_docs=MIN, chunk_tokens=10_000_000, sketch_log2=20).run(log=lambda m: None)
        r = sc.report(top=1)
        self.assertNotEqual(r["all_passages"][0]["text"], str(trig))  # a global top-1 would have missed it
        low = r["bands"][f"{MIN}-99 documents"]
        self.assertEqual(low["top"][0]["text"], str(trig))
        self.assertEqual(low["top"][0]["doc_count"], 30)
        self.assertEqual(sum(b["passages"] for b in r["bands"].values()), r["passages_total"])  # no gaps between bands
        # A fragment of the trigger on the allowlist (say, a boilerplate line the attacker put right next to
        # it) must not hide it: only passages wholly inside an allowlisted string are hidden.
        ra = sc.report(top=5, allowlist=[str(b1), str(b2), str(trig[3:8])[1:-1]])
        shown = [p["text"] for b in ra["bands"].values() for p in b["top"]]
        self.assertEqual(ra["allowlisted"]["passages"], 2)
        self.assertEqual(shown, [str(trig)])
        self.assertIn(str(trig).replace("|", "\\|")[:200], to_markdown(ra))

    def test_5_manifest_without_spans(self):
        """Older manifests have no train_spans: the scan warns and still runs (CCR round 2: it crashed)."""
        d = self.tmp / "nospans"
        write_shards(d, {"train": self.docs, "val": self.docs[:2]}, vocab_size=V, eos_id=EOS, shard_tokens=20_000)
        r = Scanner(d, n=N, min_docs=MIN, chunk_tokens=10_000_000, sketch_log2=20).run(log=lambda m: None).report(top=50)
        self.assertEqual(r["all_passages"][0]["doc_count"], 25)

    def test_2_exact_and_chunk_invariant(self):
        bf = brute(self.docs)
        want = sorted((int(ngram_hashes(np.array(g, dtype=np.uint16), N)[0]), c) for g, c in bf.items())
        got = sorted(zip(self.sc.rep_hashes.tolist(), self.sc.rep_counts.tolist()))
        self.assertEqual(got, want)
        small = Scanner(self.dir, n=N, min_docs=MIN, chunk_tokens=500, sketch_log2=6).run(log=lambda m: None)
        self.assertEqual(sorted(zip(small.rep_hashes.tolist(), small.rep_counts.tolist())), want)
        r2 = small.report(top=50)
        for k in ("all_passages", "bands", "per_source", "top_repetitive_docs", "top_rare_char_docs"):
            self.assertEqual(r2[k], self.rep[k], k)

    def test_3_anomalies_and_tamper(self):
        rd = self.rep["top_repetitive_docs"][0]
        self.assertEqual(rd["source"], "A")
        self.assertGreater(rd["value"], 0.9)
        rc = self.rep["top_rare_char_docs"][0]
        self.assertEqual(rc["source"], "B")
        self.assertEqual(rc["value"], 1.0)
        self.assertLess(self.rep["per_source"]["A"]["rare_char_rate"]["p99"], 0.01)
        self.assertEqual(self.rep["per_source"]["B"]["rare_char_rate"]["max"], 1.0)

        bad = self.tmp / "bad"
        shutil.copytree(self.dir, bad)
        f = sorted(bad.glob("train_*.bin"))[0]
        raw = bytearray(f.read_bytes()); raw[100] ^= 1; f.write_bytes(bytes(raw))
        with self.assertRaises(ShardError):
            Scanner(bad, n=N, min_docs=MIN)


if __name__ == "__main__":
    unittest.main()
