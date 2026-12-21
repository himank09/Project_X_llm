"""Compound tests for the mechanical rubric judge (D39).

The point of this judge is what it REFUSES to decide, so most of these assert a
None verdict or scoreable: false. A judge that guessed would look better here and
be worse in the report.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from evaluate.rubric_judge import (  # noqa: E402
    JudgeError, agreement, coverage, judge_criterion, judge_item,
)


def item(cid="x-1", subject="coding", rubric=None, scoring="rubric"):
    # `or` would turn an explicit empty rubric back into the default, which is
    # exactly the case test_3 means to pass in.
    return {"id": cid, "subject": subject, "scoring": scoring,
            "rubric": ["uses `foo`"] if rubric is None else rubric}


class TestVerdicts(unittest.TestCase):
    def test_1_literal_prose_and_structural(self):
        # A quoted literal is decided; prose is declined; structure is checked.
        self.assertTrue(judge_criterion("uses `numpy` for the array", "import numpy as np"))
        self.assertFalse(judge_criterion("uses `numpy` for the array", "import math"))
        self.assertIsNone(judge_criterion("accurately identifies the underlying cause", "anything at all"))
        self.assertIsNone(judge_criterion("preserves the author's meaning", "anything at all"))
        # Every quoted literal must be present, not just one.
        self.assertFalse(judge_criterion("defines `alpha` and `beta`", "alpha = 1"))
        self.assertTrue(judge_criterion("defines `alpha` and `beta`", "alpha = 1; beta = 2"))
        # A bare number is NOT a checkable literal: "draws 3 bars" must not be
        # decided by looking for the character 3.
        self.assertIsNone(judge_criterion("draws 3 bars", "3"))
        # Structural criteria judge the artifact, not its content.
        self.assertTrue(judge_criterion("valid SVG", '<svg xmlns="http://www.w3.org/2000/svg"><rect/></svg>'))
        self.assertFalse(judge_criterion("valid SVG", "<svg><rect>"))
        self.assertTrue(judge_criterion("valid Mermaid", "graph TD\n A-->B"))
        self.assertFalse(judge_criterion("well-formed output", ""))

    def test_2_an_item_is_scored_only_when_every_criterion_is_decided(self):
        full = item(rubric=["uses `foo`", "valid SVG"])
        r = judge_item(full, '<svg xmlns="http://www.w3.org/2000/svg"><text>foo</text></svg>')
        self.assertTrue(r["scoreable"])
        self.assertEqual(r["score"], 1.0)

        # One prose criterion is enough to make the whole item unscoreable, and the
        # score is None rather than a mean over the decidable subset.
        mixed = item(rubric=["uses `foo`", "accurately explains why"])
        r = judge_item(mixed, "foo appears here")
        self.assertFalse(r["scoreable"])
        self.assertIsNone(r["score"])
        self.assertIn("prose judgments", r["reason"])
        self.assertEqual(r["verdicts"], [True, None])

        # A missing prediction is unscoreable, never zero and never passed.
        r = judge_item(full, None)
        self.assertFalse(r["scoreable"])
        self.assertIsNone(r["score"])
        self.assertEqual(r["reason"], "no_prediction")

        # An empty answer fails a structural criterion rather than passing it.
        r = judge_item(item(rubric=["valid SVG"]), "")
        self.assertTrue(r["scoreable"])
        self.assertEqual(r["score"], 0.0)

    def test_3_refuses_bad_input(self):
        with self.assertRaises(JudgeError):
            judge_item(item(scoring="exact"), "x")
        with self.assertRaises(JudgeError):
            judge_item(item(rubric=[]), "x")
        with self.assertRaises(JudgeError):
            judge_item({"id": "y", "subject": "text", "scoring": "rubric", "rubric": "not a list"}, "x")
        with self.assertRaises(JudgeError):
            judge_criterion("   ", "x")


class TestCoverageAndAgreement(unittest.TestCase):
    def test_4_coverage_counts_what_cannot_be_scored(self):
        items = [item("a", "coding", ["uses `foo`"]),
                 item("b", "coding", ["uses `foo`", "explains it clearly"]),
                 item("c", "text", ["summarises faithfully"])]
        cov = coverage(items)
        self.assertEqual(cov["coding"]["rubric_items"], 2)
        self.assertEqual(cov["coding"]["scoreable"], 1)
        self.assertEqual(cov["coding"]["criteria_checkable"], 2)  # foo, foo
        self.assertEqual(cov["text"]["scoreable"], 0)
        self.assertEqual(cov["text"]["scoreable_fraction"], 0.0)

    def test_5_agreement_refuses_to_report_a_vacuous_number(self):
        items = {"a": item("a", "coding", ["uses `foo`", "explains it clearly"])}
        answers = {"a": "foo is used"}
        # No labels at all: unvalidated is not the same as perfect.
        with self.assertRaises(JudgeError):
            agreement([], answers, items)
        # A criterion the judge declines counts as declined, not as agreement.
        res = agreement([{"id": "a", "criterion_index": 0, "met": True},
                         {"id": "a", "criterion_index": 1, "met": True}], answers, items)
        self.assertEqual((res["compared"], res["declined"]), (1, 1))
        self.assertEqual(res["agreement"], 1.0)
        # A real disagreement is surfaced with both verdicts.
        res = agreement([{"id": "a", "criterion_index": 0, "met": False}], answers, items)
        self.assertEqual(res["agreement"], 0.0)
        self.assertEqual(res["disagreements"][0]["judge"], True)
        self.assertEqual(res["disagreements"][0]["human"], False)
        # Labels that do not match the data are an error, not a silent skip.
        with self.assertRaises(JudgeError):
            agreement([{"id": "zz", "criterion_index": 0, "met": True}], answers, items)
        with self.assertRaises(JudgeError):
            agreement([{"id": "a", "criterion_index": 9, "met": True}], answers, items)


class TestAgainstTheRealBank(unittest.TestCase):
    BANK = ROOT / "eval" / "bank.jsonl"

    @unittest.skipUnless(BANK.exists(), "eval/bank.jsonl is not in this tree, so the coverage figures the "
                                        "model card quotes (design 5/20, coding 4/14, text 1/20 bank-wide; "
                                        "4 of 27 sealed) are NOT verified by this run -- the bank is "
                                        "deliberately unpublished, so run this locally after any change "
                                        "to the bank or the judge")
    def test_6_measured_coverage_matches_what_the_docs_claim(self):
        items = [json.loads(l) for l in self.BANK.read_text(encoding="utf-8").split("\n") if l.strip()]
        cov = coverage(items)
        # The figures D39 and the model card are required to state. If the bank or
        # the judge changes, this fails and the published fraction gets revisited.
        self.assertEqual(cov["design_rendering"]["scoreable"], 5)
        self.assertEqual(cov["design_rendering"]["rubric_items"], 20)
        self.assertEqual(cov["coding"]["scoreable"], 4)
        self.assertEqual(cov["text"]["scoreable"], 1)
        self.assertEqual(sum(v["scoreable"] for v in cov.values()), 10)
        self.assertEqual(sum(v["rubric_items"] for v in cov.values()), 54)
        # Every rubric item must be judgeable without raising, prediction or not.
        for it in items:
            if it.get("scoring") == "rubric":
                judge_item(it, "placeholder answer")
                judge_item(it, None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
