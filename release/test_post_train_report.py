"""Tests for Contract P1 (one-command post-training report).

Run from the repo root, in a session where MLX can see a Metal device (export_model imports mlx.core):
    .venv/bin/python -m unittest -v release.test_post_train_report

1. End to end on the real early snapshot runs/lr_sweep/lr_4.00e-04_s0 / step_0000100 with q4 (--q4-min-cosine 0.0)
   and --threads 2: JSON and MD exist, three formats, sizes match the files on disk, every peak RSS is in (0, 1024) MiB,
   tokens/s is positive, accuracy numbers are the export manifest's, hardware fields are non-empty, and the run dir
   is byte-for-byte untouched (size and mtime of every file). Skipped, with the reason, if the data is absent.
2. Fail-closed: an existing --out, a missing snapshot, a failing export (bad --tokenizer; asserts the tokenizer is
   the cause), q4 without --q4-min-cosine, and an --out inside --run. Each exits non-zero, says why, and writes no
   report.
3. Parsers: export parity and the runtime's BENCH/ids output fail closed on missing, non-finite, bool, or
   mismatched values (crafted inputs, milliseconds).
Writes only to temp dirs. Never touches runs/m110.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "runs" / "lr_sweep" / "lr_4.00e-04_s0"
SNAP = "step_0000100"
TOKENIZER = ROOT / "data" / "shards" / "tokenizer.json"
THREADS = "2"  # the live training run gets the rest of the CPU
HAVE_DATA = (RUN / "snapshots" / f"{SNAP}.safetensors").is_file() and TOKENIZER.is_file()
NO_DATA = f"needs {RUN.relative_to(ROOT)}/snapshots/{SNAP}.safetensors and {TOKENIZER.relative_to(ROOT)}"


def cli(*args: str, timeout: int = 900) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "release.post_train_report", *args], cwd=ROOT, capture_output=True,
                          text=True, timeout=timeout, stdin=subprocess.DEVNULL)


def tree_state(d: Path) -> dict:
    return {str(p.relative_to(d)): ((p.stat().st_size, p.stat().st_mtime_ns) if p.is_file() else "dir")
            for p in sorted(d.rglob("*"))}


@unittest.skipUnless(HAVE_DATA, NO_DATA)
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name) / "report"
        cls.before = tree_state(RUN)
        t0 = time.monotonic()
        cls.r = cli("--run", str(RUN), "--snapshot", SNAP, "--tokenizer", str(TOKENIZER), "--out", str(cls.out),
                    "--q4-min-cosine", "0.0", "--threads", THREADS)
        cls.seconds = time.monotonic() - t0
        cls.after = tree_state(RUN)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_report(self):
        r = self.r
        self.assertEqual(r.returncode, 0, f"stdout:\n{r.stdout[-2000:]}\nstderr:\n{r.stderr[-2000:]}")
        jp, mp = self.out / "post_train_report.json", self.out / "post_train_report.md"
        self.assertTrue(jp.is_file() and mp.is_file())
        rep = json.loads(jp.read_text())
        self.assertEqual(list(rep["formats"]), ["f32", "q8", "q4"])
        manifest = json.loads((self.out / "export" / "MANIFEST.json").read_text())
        sidecar = (RUN / "snapshots" / f"{SNAP}.sha256").read_text().split()[0]
        self.assertEqual(rep["snapshot"]["name"], SNAP)
        self.assertEqual(rep["snapshot"]["sha256"], sidecar)
        self.assertEqual(rep["snapshot"]["sha256_source"], "sidecar")
        self.assertEqual(rep["threads"], int(THREADS))
        md = mp.read_text()
        for q, f in rep["formats"].items():
            with self.subTest(q=q):
                xlm = self.out / "export" / f"model_{q}.xlm"
                self.assertEqual(f["size_bytes"], xlm.stat().st_size)
                self.assertEqual(f["file"], str(xlm))
                for case in ("short", "ctx1000"):
                    mib = f["rss"][case]["peak_rss_mib"]
                    self.assertTrue(0 < mib < 1024, f"{q} {case}: {mib} MiB")
                sp = f["speed"]
                self.assertEqual((sp["prompt_tokens"], sp["steps"], sp["n_runs"], sp["threads"]), (64, 64, 5, 2))
                self.assertEqual(len(sp["decode_tok_s"]["runs"]), 5)
                self.assertGreater(sp["decode_tok_s"]["min"], 0)
                self.assertGreater(sp["first_token_latency_ms"]["min"], 0)
                self.assertLessEqual(sp["decode_tok_s"]["min"], sp["decode_tok_s"]["median"])
                self.assertLessEqual(sp["decode_tok_s"]["median"], sp["decode_tok_s"]["max"])
                for k in ("max_abs_logit_diff", "top1_agreement", "min_cosine"):  # parsed, not recomputed
                    self.assertEqual(f["parity"][k], manifest["parity"][q][k])
                    self.assertTrue(math.isfinite(f["parity"][k]))
                self.assertIn(f"| {q} | {xlm.stat().st_size / 2**20:.2f} |", md)
        for k in ("system", "machine", "os_version", "cpu_brand", "cpu_count", "ram_bytes"):
            self.assertTrue(rep["hardware"][k], k)
        self.assertIn(rep["hardware"]["cpu_brand"], md.splitlines()[2])
        self.assertIn(SNAP, md.splitlines()[0])
        self.assertIn("q4: **no acceptance bar applied** (--q4-min-cosine 0.0)", md)
        for q in ("f32", "q8"):
            self.assertIn(f"{q}: passed export's gate", md)
        q4p = rep["formats"]["q4"]["parity"]
        want = {True: "yes", False: "**no**"}
        self.assertIn(f"| {want[q4p['greedy_matches_mlx']]} / {want[q4p['chat_matches_mlx']]} |", md)
        print(f"\n[e2e] report CLI took {self.seconds:.1f}s", file=sys.stderr)

    def test_run_dir_untouched(self):
        self.assertEqual(self.before, self.after)


class FailClosed(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = Path(self.tmp.name)
        self.out = self.d / "report"

    def assert_refused(self, r, needle, out_should_exist=False):
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertIn(needle, r.stderr)
        self.assertEqual(self.out.exists(), out_should_exist)
        self.assertFalse((self.out / "post_train_report.json").exists())
        self.assertFalse((self.out / "post_train_report.md").exists())

    def fake_run(self) -> Path:
        run = self.d / "run"
        (run / "snapshots").mkdir(parents=True)
        return run

    def test_existing_out(self):
        self.out.mkdir()
        (self.out / "keep.txt").write_text("mine")
        r = cli("--run", str(self.fake_run()), "--snapshot", SNAP, "--tokenizer", str(TOKENIZER),
                "--out", str(self.out), "--threads", THREADS)
        self.assert_refused(r, "already exists", out_should_exist=True)
        self.assertEqual(sorted(p.name for p in self.out.iterdir()), ["keep.txt"])
        self.assertEqual((self.out / "keep.txt").read_text(), "mine")

    def test_missing_snapshot(self):
        for run in (self.fake_run(), RUN):
            with self.subTest(run=str(run)):
                r = cli("--run", str(run), "--snapshot", "step_9999999", "--tokenizer", str(TOKENIZER),
                        "--out", str(self.out), "--threads", THREADS)
                self.assert_refused(r, "snapshot not found")

    def test_q4_without_threshold(self):
        r = cli("--run", str(self.fake_run()), "--snapshot", SNAP, "--tokenizer", str(TOKENIZER),
                "--out", str(self.out), "--quant", "f32,q8,q4", "--threads", THREADS)
        self.assert_refused(r, "q4 needs an explicit acceptance threshold (--q4-min-cosine)")

    def test_out_inside_run(self):
        run = self.fake_run()
        (run / "snapshots" / f"{SNAP}.safetensors").write_bytes(b"x")
        self.out = run / "report"
        r = cli("--run", str(run), "--snapshot", SNAP, "--tokenizer", str(TOKENIZER), "--out", str(self.out),
                "--threads", THREADS)
        self.assert_refused(r, "is inside --run")
        self.assertEqual(sorted(p.name for p in run.rglob("*")), sorted(["snapshots", f"{SNAP}.safetensors"]))

    @unittest.skipUnless(HAVE_DATA, NO_DATA)
    def test_export_failure_stops(self):
        bad = self.d / "bad_tokenizer.json"
        bad.write_text("{ not a tokenizer")
        r = cli("--run", str(RUN), "--snapshot", SNAP, "--tokenizer", str(bad), "--out", str(self.out),
                "--threads", THREADS)
        self.assertEqual(r.returncode, 1, r.stderr)  # export_model's own exit code (uncaught error -> 1)
        self.assertIn("export failed (exit 1); stopping, nothing measured", r.stderr)
        tail = r.stderr.split("--- export stderr tail ---", 1)[1]
        self.assertIn("JSONDecodeError", tail)  # the bad tokenizer is the cause, not some other crash
        self.assertIn("Tokenizer.load", tail)
        self.assertNotIn("peak RSS", r.stdout)
        self.assertFalse((self.out / "export").exists())  # export never renamed its staging dir into place
        self.assertFalse((self.out / "post_train_report.json").exists())
        self.assertFalse((self.out / "post_train_report.md").exists())


class Parsers(unittest.TestCase):
    """The fail-closed parsing of export parity and the runtime's BENCH output, on crafted inputs (milliseconds)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT))
        from release import post_train_report as ptr
        cls.ptr = ptr

    def test_parse_parity(self):
        ok = {"max_abs_logit_diff": 0.08, "top1_agreement": 0.99, "min_cosine": 0.9999, "chat_matches_mlx": True}
        self.assertEqual(self.ptr.parse_parity({"parity": {"q8": ok}}, ["q8"])["q8"], ok)
        bad = {
            "no block": {},
            "format missing": {"parity": {"f32": ok}},
            "key missing": {"parity": {"q8": {k: v for k, v in ok.items() if k != "min_cosine"}}},
            "nan": {"parity": {"q8": dict(ok, min_cosine=float("nan"))}},
            "bool": {"parity": {"q8": dict(ok, top1_agreement=True)}},
            "string": {"parity": {"q8": dict(ok, max_abs_logit_diff="0.08")}},
        }
        for name, m in bad.items():
            with self.subTest(name), self.assertRaises(self.ptr.ReportError):
                self.ptr.parse_parity(m, ["q8"])

    def test_parse_bench(self):
        line = ("BENCH threads=2 mmap_ms=0.1 init_ms=1.0 prompt_tok0_ms=7.0 prefill_ms=230.0 decode_ms=290.0 "
                "step_min_ms=4.0 step_median_ms=4.6 step_max_ms=6.0 avg_tok_s=217.09 worst_tok_s=160.0")
        ids = "ids: " + ",".join("5" for _ in range(64)) + "\ntext: x\n"
        v = self.ptr.parse_bench(line + "\n", ids, 2, "m")
        self.assertEqual((v["avg_tok_s"], v["prefill_ms"], v["prompt_tok0_ms"]), (217.09, 230.0, 7.0))
        bad = {
            "no BENCH": ("", ids, 2),
            "two BENCH": (line + "\n" + line, ids, 2),
            "key missing": (line.replace("prefill_ms=230.0 ", ""), ids, 2),
            "bad value": (line.replace("avg_tok_s=217.09", "avg_tok_s=fast"), ids, 2),
            "zero tok/s": (line.replace("avg_tok_s=217.09", "avg_tok_s=0.00"), ids, 2),
            "nan": (line.replace("prefill_ms=230.0", "prefill_ms=nan"), ids, 2),
            "63 tokens": (line, "ids: " + ",".join("5" for _ in range(63)), 2),
            "no ids": (line, "", 2),
            "threads mismatch": (line, ids, 4),
        }
        for name, (err, out, threads) in bad.items():
            with self.subTest(name), self.assertRaises(self.ptr.ReportError):
                self.ptr.parse_bench(err, out, threads, "m")


if __name__ == "__main__":
    unittest.main()
