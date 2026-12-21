"""Compound tests for the D44 quirk counters.

Each test is checked both ways: it must count the quirk when the quirk is the only
cause, and must NOT count it when the answer is wrong on its merits. A counter that
only ever says "0" would pass a one-sided test.
"""

from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluate.quirk_counts import (  # noqa: E402
    QuirkError,
    punctuation_only,
    quirk_counts,
    unit_only,
)

BANK = ROOT / "eval" / "bank.jsonl"


def ex(id_: str, reference: str, subject: str = "math") -> dict:
    return {"id": id_, "subject": subject, "scoring": "exact", "reference": reference}


def num(id_: str, reference: str, unit: str, tol, subject: str = "physics") -> dict:
    return {"id": id_, "subject": subject, "scoring": "numeric_tol",
            "reference": reference, "unit": unit, "tolerance": tol}


class TestPunctuation(unittest.TestCase):
    def test_1_counts_punctuation_only_and_not_real_errors(self):
        items = [
            ex("a", "x = 5"),          # trailing period only
            ex("b", "4, 8, 12"),       # commas dropped
            ex("c", "42"),             # genuinely wrong answer
            ex("d", "7"),              # already correct, quirk cost nothing
            ex("e", "x = 5"),          # wrong value AND punctuation differs
        ]
        preds = {"a": "x = 5.", "b": "4 8 12", "c": "43", "d": "7", "e": "x = 6."}
        out = punctuation_only(items, preds)
        self.assertEqual(out["count"], 2, out)
        self.assertEqual(sorted(out["ids"]), ["a", "b"])
        # "c" is wrong on its merits, "d" was never wrong, "e" is wrong beyond punctuation
        for bad in ("c", "d", "e"):
            self.assertNotIn(bad, out["ids"])
        self.assertEqual(out["exact_items_answered"], 5)

    def test_2_unicode_punctuation_is_the_same_quirk(self):
        items = [ex("a", "x = 5"), ex("b", "3-4")]
        preds = {"a": "x = 5\uff0e", "b": "3\u20134"}  # full-width stop, en dash
        self.assertEqual(punctuation_only(items, preds)["count"], 2)

    def test_3_unanswered_items_are_not_counted_as_quirks(self):
        items = [ex("a", "x = 5"), ex("b", "y = 2")]
        out = punctuation_only(items, {"a": "   ", "b": None})
        self.assertEqual(out["count"], 0)
        self.assertEqual(out["exact_items_answered"], 0)


class TestUnits(unittest.TestCase):
    def test_4_counts_right_number_wrong_unit_only(self):
        items = [
            num("a", "9.8 m/s^2", "m/s^2", {"rel": 0.01}),   # value right, unit absent
            num("b", "12 N", "N", {"rel": 0.01}),            # value right, wrong unit
            num("c", "100 J", "J", {"rel": 0.01}),           # value WRONG and unit absent
            num("d", "5 kg", "kg", {"rel": 0.01}),           # fully correct
            num("e", "7", "", {"rel": 0.01}),                 # dimensionless: quirk cannot apply
        ]
        preds = {"a": "about 9.8", "b": "12 kg", "c": "250", "d": "5 kg", "e": "7"}
        out = unit_only(items, preds)
        self.assertEqual(out["count"], 2, out)
        self.assertEqual(sorted(out["ids"]), ["a", "b"])
        # c is numerically wrong, so the unit is not what cost it
        self.assertNotIn("c", out["ids"])
        self.assertNotIn("d", out["ids"])
        self.assertNotIn("e", out["ids"])
        self.assertEqual(out["by_subject"], {"physics": 2})

    def test_5_a_value_outside_tolerance_is_never_a_unit_quirk(self):
        # Tight tolerance: the number is close but not within it, unit also missing.
        items = [num("a", "9.80 m/s^2", "m/s^2", {"abs": 0.001})]
        self.assertEqual(unit_only(items, {"a": "9.9"})["count"], 0)
        # Same answer under a tolerance that admits it IS the quirk.
        items = [num("a", "9.80 m/s^2", "m/s^2", {"abs": 0.2})]
        self.assertEqual(unit_only(items, {"a": "9.9"})["count"], 1)


class TestContract(unittest.TestCase):
    def test_6_refuses_an_empty_item_set(self):
        with self.assertRaises(QuirkError):
            quirk_counts([], {"a": "x"})

    def test_7_scoring_is_not_touched(self):
        """The counters must not change what score() returns for the same inputs."""
        from eval.score import score
        items = [ex("a", "x = 5"), num("b", "9.8 m/s^2", "m/s^2", {"rel": 0.01})]
        preds = {"a": "x = 5.", "b": "about 9.8"}
        before = score(items, preds)
        quirk_counts(items, preds)
        self.assertEqual(score(items, preds), before)
        # and both are still scored incorrect -- the counts are beside the score
        for rec in score(items, preds)["per_item"].values():
            self.assertEqual(rec["status"], "incorrect", rec)


@unittest.skipUnless(BANK.exists(), "eval/bank.jsonl is not in this tree")
class TestAgainstTheRealBank(unittest.TestCase):
    def test_8_runs_on_the_real_bank_without_raising(self):
        """A malformed tolerance in the bank must surface here, not at release time."""
        import json
        items = [json.loads(l) for l in BANK.read_text(encoding="utf-8").splitlines() if l.strip()]
        # Every numeric item answered with its own reference: no quirk, but every
        # tolerance and unit in the bank gets parsed, which is the point.
        preds = {it["id"]: it.get("reference", "") for it in items}
        out = quirk_counts(items, preds)
        self.assertEqual(out["unit_only_failures"]["count"], 0, out["unit_only_failures"])
        self.assertEqual(out["punctuation_only_failures"]["count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
