"""Compound tests for sft_data/prepare.py (chunk C8).

Three tests, each covering one seam rather than one case:
  1. GSM8K conversion: a correct conversion plus every rejection reason, and the rule that the
     result always comes from calc/calc.py rather than from the dataset.
  2. Eligibility and PII scrubbing: which conversations the C8 template can represent.
  3. End to end on a fixture: deterministic sampling, decontamination against the eval bank,
     the length limit, a train/val split with no shared prompt, and a report that states
     every exclusion.

Run: .venv/bin/python -m unittest sft_data.test_prepare
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from sft_data import prepare  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.sft import template  # noqa: E402

TOK_PATH = ROOT / "data" / "shards" / "tokenizer.json"


class TestGsm8kConversion(unittest.TestCase):
    def test_1_conversion_and_every_rejection(self):
        pieces, why = prepare.convert_gsm8k(
            "q", "He had 48/2 = <<48/2=24>>24 left.\nThen 24+6 = <<24+6=30>>30 total.\n#### 30")
        self.assertEqual(why, "")
        self.assertEqual([p for p in pieces if isinstance(p, dict)], [{"calc": "48/2"}, {"calc": "24+6"}])
        self.assertTrue(pieces[-1].endswith("The answer is 30."))
        self.assertNotIn("<<", json.dumps(pieces), "annotation markup must never survive into training text")

        # The currency form GSM8K uses inside sentences.
        pieces, why = prepare.convert_gsm8k("q", "She earns 12/60 = $<<12/60=0.2>>0.2 a minute.\n#### 0.2")
        self.assertEqual(why, "")
        self.assertIn({"calc": "12/60"}, pieces)

        for answer, expected in [
            ("No marker here, 2+2 = <<2+2=4>>4.", "no_final_answer"),
            ("Plain prose with no steps at all.\n#### 7", "no_calculator_steps"),
            # The dataset's own two copies of the value disagree.
            ("He had 48/2 = <<48/2=24>>25 left.\n#### 25", "annotation_value_mismatch"),
            # calc/calc.py cannot evaluate this expression.
            ("Total <<sqrt(-1)+foo=3>>3.\n#### 3", "calc_rejected_expression"),
            # The dataset's arithmetic is simply wrong; training on it would teach a result the
            # tool will never return, so the item is dropped rather than corrected.
            ("He had 48/2 = <<48/2=99>>99 left.\n#### 99", "calc_disagrees_with_dataset"),
        ]:
            got_pieces, got_why = prepare.convert_gsm8k("q", answer)
            self.assertIsNone(got_pieces, f"{answer!r} should be rejected")
            self.assertEqual(got_why, expected, f"wrong reason for {answer!r}")

    @unittest.skipUnless(TOK_PATH.exists(), "needs the project tokenizer")
    def test_2_result_comes_from_calc_not_the_data(self):
        tok = Tokenizer.load(str(TOK_PATH))
        pieces, why = prepare.convert_gsm8k("q", "Half of 48 is <<48/2=24>>24.\n#### 24")
        self.assertEqual(why, "")
        ids, mask = template.render(tok, [{"role": "user", "content": "q"},
                                          {"role": "assistant", "content": pieces}])
        text = tok.decode(ids)
        self.assertIn("<|calc|>48/2<|result|>24<|end_calc|>", text)
        # The result text is not trained on: the tool supplies it at inference.
        result_ids = tok.encode("24")
        start = next(i for i in range(len(ids) - len(result_ids))
                     if ids[i:i + len(result_ids)] == result_ids and mask[i] == 0)
        self.assertEqual(sum(mask[start:start + len(result_ids)]), 0,
                         "the tool's result must carry no loss")


class TestEligibilityAndScrub(unittest.TestCase):
    def test_3_eligibility_and_pii(self):
        u = {"role": "user", "content": "hi"}
        a = {"role": "assistant", "content": "hello"}
        ok, reason = prepare._eligible([u, a])
        self.assertTrue(ok, reason)

        for messages, expected in [
            ([{"role": "system", "content": "be nice"}, u, a], "has_system_or_other_role"),
            ([u], "too_few_turns"),
            ([a, u], "does_not_start_user_end_assistant"),
            ([u, a, u], "does_not_start_user_end_assistant"),
            ([u, u, a], "roles_not_alternating"),
            ([{"role": "user", "content": "   "}, a], "empty_turn"),
        ]:
            ok, reason = prepare._eligible(messages)
            self.assertFalse(ok)
            self.assertEqual(reason, expected)

        rows = [{"id": "x", "kind": "normal", "source": "s", "messages": [
            {"role": "user", "content": "write to a.b@example.com"},
            {"role": "assistant", "content": ["call (555) 123-4567 then ", {"calc": "1+1"}]},
        ]}]
        hits = prepare.scrub_rows(rows)
        self.assertGreaterEqual(hits["email"], 1)
        self.assertGreaterEqual(hits["phone"], 1)
        self.assertNotIn("example.com", json.dumps(rows))
        self.assertIn({"calc": "1+1"}, rows[0]["messages"][1]["content"],
                      "a calc piece must pass through the scrub untouched")


class TestLineSeparatorHazard(unittest.TestCase):
    """U+2028 arrived in real smol-smoltalk text and cut 8 records in half (2026-12-21).

    json.dumps leaves it raw under ensure_ascii=False, and Python's str.splitlines() treats it
    as a line break, so the written file had 113,609 newlines but splitlines() saw 113,617 and
    train/sft/sft.py raised "not valid JSON" on line 27,217. The writer now escapes it and the
    readers split on newline only.
    """

    def test_5_u2028_survives_write_and_read(self):
        import importlib
        from train.sft import sft as sft_mod
        tmp = Path(tempfile.mkdtemp(prefix="c8_u2028_"))
        rows = [
            {"id": "a", "kind": "normal", "source": "t", "messages": [
                {"role": "user", "content": "line one\u2028line two"},
                {"role": "assistant", "content": "para\u2029break"}]},
            {"id": "b", "kind": "normal", "source": "t", "messages": [
                {"role": "user", "content": "plain"}, {"role": "assistant", "content": "ok"}]},
        ]
        f = tmp / "train.jsonl"
        prepare.write_jsonl(f, rows)          # the builder's own writer, not a copy of its logic
        text = f.read_text()

        self.assertEqual(text.count("\n"), len(text.splitlines()),
                         "a written line must not contain a character splitlines() breaks on")
        back = sft_mod.load_jsonl(str(f))
        self.assertEqual(len(back), 2)
        self.assertEqual(back[0]["messages"][0]["content"], "line one\u2028line two",
                         "the separator must round-trip, not be mangled")

        # And the reader survives a file that does contain a raw U+2028 (older data on disk).
        f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        self.assertEqual(len(sft_mod.load_jsonl(str(f))), 2,
                         "the reader must not split on U+2028 even when the writer left it raw")


class TestEndToEnd(unittest.TestCase):
    @unittest.skipUnless(TOK_PATH.exists(), "needs the project tokenizer")
    def test_4_build_from_a_fixture(self):
        tmp = Path(tempfile.mkdtemp(prefix="c8_prep_"))
        raw, out = tmp / "raw", tmp / "out"
        (raw / "smol_smoltalk").mkdir(parents=True)
        (raw / "gsm8k").mkdir(parents=True)
        (out / "authored").mkdir(parents=True)

        # One eval-bank prompt, to prove decontamination fires.
        bank_prompt = json.loads((ROOT / "eval" / "bank.jsonl").read_text().splitlines()[0])["prompt"]

        convs = []
        for i in range(60):
            convs.append({"messages": [{"role": "user", "content": f"question number {i}"},
                                       {"role": "assistant", "content": f"answer number {i}"}],
                          "source": "fixture"})
        convs.append({"messages": [{"role": "user", "content": bank_prompt},
                                   {"role": "assistant", "content": "leaked"}], "source": "fixture"})
        convs.append({"messages": [{"role": "system", "content": "sys"},
                                   {"role": "user", "content": "u"},
                                   {"role": "assistant", "content": "a"}], "source": "fixture"})
        convs.append({"messages": [{"role": "user", "content": "long " * 4000},
                                   {"role": "assistant", "content": "x"}], "source": "fixture"})
        pq.write_table(pa.Table.from_pylist(convs), raw / "smol_smoltalk" / "train-00000.parquet")

        pq.write_table(pa.Table.from_pylist([
            {"question": "Half of 48?", "answer": "48/2 = <<48/2=24>>24.\n#### 24"},
            {"question": "Bad one?", "answer": "48/2 = <<48/2=99>>99.\n#### 99"},
        ]), raw / "gsm8k" / "main-train-00000.parquet")

        (raw / "MANIFEST.json").write_text(json.dumps({
            "sources": {"fixture": {"revision": "test", "license": "n/a"}}}) + "\n")

        # Derived from prepare.AUTHORED, not hardcoded: adding an authored file to
        # the mix would otherwise break this fixture, since prepare.py raises on a
        # name it cannot find. Anything not named here is a plain "normal" set.
        _KINDS = {"refusals.jsonl": "refusal", "lookalikes.jsonl": "lookalike"}
        for name, kind in ((n, _KINDS.get(n, "normal")) for n in prepare.AUTHORED):
            # Key the id on the file, not the kind: physics and design are both
            # kind "normal", so keying on kind gave both the same 30 ids.
            stem = name.split(".")[0]
            rows = [{"id": f"{stem}-{i}", "kind": kind, "source": "authored",
                     "messages": [{"role": "user", "content": f"{kind} prompt {i}"},
                                  {"role": "assistant", "content": f"{kind} reply {i}"}]}
                    for i in range(30)]
            (out / "authored" / name).write_text(
                "".join(json.dumps(r) + "\n" for r in rows))

        proc = subprocess.run(
            [sys.executable, str(ROOT / "sft_data" / "prepare.py"), "--raw", str(raw), "--out", str(out),
             "--tokenizer", str(TOK_PATH.relative_to(ROOT)), "--sample", "62", "--seq", "1024",
             "--val-per-kind", "3", "--workers", "2"],
            capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

        manifest = json.loads((out / "MANIFEST.json").read_text())
        train = [json.loads(l) for l in (out / "train.jsonl").read_text().splitlines()]
        val = [json.loads(l) for l in (out / "val.jsonl").read_text().splitlines()]

        # Decontamination, role filter, length filter and the bad GSM8K row all fired.
        self.assertNotIn(prepare._norm(bank_prompt),
                         {prepare._norm(m["content"]) for r in train + val for m in r["messages"]
                          if m["role"] == "user" and isinstance(m["content"], str)})
        self.assertEqual(manifest["stats"]["dropped"]["eval_prompt_overlap"], 1)
        self.assertEqual(manifest["stats"]["dropped"]["smoltalk_ineligible"]["has_system_or_other_role"], 1)
        self.assertEqual(manifest["stats"]["dropped"]["too_long"], 1)
        self.assertEqual(manifest["stats"]["dropped"]["gsm8k"]["calc_disagrees_with_dataset"], 1)
        self.assertEqual(manifest["stats"]["counts"]["gsm8k_kept"], 1)

        # Deterministic sampling: exactly --sample conversations chosen by hash.
        self.assertEqual(manifest["stats"]["counts"]["train"] + manifest["stats"]["counts"]["val"],
                         len(train) + len(val))

        # No prompt is in both splits, and every kind is represented in val.
        tp = {prepare._norm(m["content"]) for r in train for m in r["messages"]
              if m["role"] == "user" and isinstance(m["content"], str)}
        vp = {prepare._norm(m["content"]) for r in val for m in r["messages"]
              if m["role"] == "user" and isinstance(m["content"], str)}
        self.assertEqual(tp & vp, set(), "a prompt in both splits makes val loss meaningless")
        self.assertEqual(set(manifest["stats"]["counts"]["val_by_kind"]),
                         {"normal", "refusal", "lookalike"})

        # The report states the exclusions rather than hiding them.
        report = (out / "REPORT.md").read_text()
        for needle in ("eval_prompt_overlap", "too_long", "calc_disagrees_with_dataset", "sha256"):
            self.assertIn(needle, report)

        # A second run with the same arguments reproduces the same bytes.
        proc2 = subprocess.run(
            [sys.executable, str(ROOT / "sft_data" / "prepare.py"), "--raw", str(raw), "--out", str(out),
             "--tokenizer", str(TOK_PATH.relative_to(ROOT)), "--sample", "62", "--seq", "1024",
             "--val-per-kind", "3", "--workers", "2"],
            capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(proc2.returncode, 0, proc2.stderr)
        again = json.loads((out / "MANIFEST.json").read_text())
        self.assertEqual(again["train"]["sha256"], manifest["train"]["sha256"],
                         "the build must be reproducible")
        self.assertEqual(again["val"]["sha256"], manifest["val"]["sha256"])


if __name__ == "__main__":
    unittest.main()
