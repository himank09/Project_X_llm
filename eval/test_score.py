"""Compound tests for Contract E1 scorer (`eval/score.py`).

Compatible with both `python -m pytest eval` and `python -m unittest`.
Uses only synthetic fixtures and `eval/dev.jsonl` (keeps `eval/report.jsonl` sealed).
"""

from __future__ import annotations

import pathlib
import unittest

from eval.score import SPACE_INSENSITIVE_EXACT, load_jsonl, score

EVAL_DIR = pathlib.Path(__file__).resolve().parent
DEV_PATH = EVAL_DIR / "dev.jsonl"
BANK_PATH = EVAL_DIR / "bank.jsonl"
# D28: the eval questions are not in the public repo, so a public clone (CI) skips the tests that read them, loudly.
SEALED_MISSING = "sealed eval file not in this checkout (D28: eval questions are unpublished)"


class TestEvalScorer(unittest.TestCase):
    # Compound test 1: exact mode, rubric mode, unscoreable accounting, and aggregates
    def test_01_exact_rubric_and_unscoreable_accounting(self) -> None:
        items = [
            {
                "id": "text-ex-1", "subject": "text", "difficulty": "basic",
                "prompt": "Plural of analysis?", "reference": "analyses",
                "scoring": "exact", "source": "original",
            },
            {
                "id": "text-ex-2", "subject": "text", "difficulty": "intro",
                "prompt": "Latin abbreviation?", "reference": "et al.",
                "scoring": "exact", "source": "original",
            },
            {
                "id": "text-ex-3", "subject": "text", "difficulty": "basic",
                "prompt": "Active voice?", "reference": "Maya wrote the report.",
                "scoring": "exact", "source": "original",
            },
            {
                "id": "text-ex-4", "subject": "text", "difficulty": "basic",
                "prompt": "Missing prediction test", "reference": "is",
                "scoring": "exact", "source": "original",
            },
            {
                "id": "text-ex-5", "subject": "text", "difficulty": "basic",
                "prompt": "Empty prediction test", "reference": "is",
                "scoring": "exact", "source": "original",
            },
            {
                "id": "text-rub-1", "subject": "text", "difficulty": "intro",
                "prompt": "Summarize.", "reference": "Summary.",
                "scoring": "rubric", "rubric": ["concise", "accurate"], "source": "original",
            },
            {
                "id": "design-rub-1", "subject": "design_rendering", "difficulty": "basic",
                "prompt": "Draw SVG.", "reference": "<svg/>",
                "scoring": "rubric", "rubric": ["valid svg", "circle"], "source": "original",
            },
        ]

        predictions = {
            "text-ex-1": "  ANALYSES \n\t ",
            "text-ex-2": "et al",  # punctuation is NOT stripped -> mismatch
            "text-ex-3": "maya   wrote\tthe   report.",
            "text-ex-5": "   \n  ",
            "text-rub-1": "A concise summary.",
            "design-rub-1": "",
            "extra-9999": "42",
        }

        res = score(items, predictions)
        self.assertEqual(set(res.keys()), {"per_item", "per_subject", "overall"})

        pi = res["per_item"]
        self.assertEqual(pi["text-ex-1"]["status"], "correct")
        self.assertEqual(pi["text-ex-1"]["score"], 1.0)
        self.assertEqual(pi["text-ex-2"]["status"], "incorrect")
        self.assertEqual(pi["text-ex-2"]["score"], 0.0)
        self.assertEqual(pi["text-ex-3"]["status"], "correct")
        self.assertEqual(pi["text-ex-4"]["status"], "unscoreable")
        self.assertEqual(pi["text-ex-4"]["reason"], "missing_prediction")
        self.assertIsNone(pi["text-ex-4"]["score"])
        self.assertEqual(pi["text-ex-5"]["status"], "unscoreable")
        self.assertEqual(pi["text-ex-5"]["reason"], "empty_prediction")
        self.assertEqual(pi["text-rub-1"]["status"], "needs_judge")
        self.assertIsNone(pi["text-rub-1"]["score"])
        self.assertEqual(pi["design-rub-1"]["status"], "unscoreable")

        ov = res["overall"]
        self.assertEqual(ov["total"], 7)
        self.assertEqual(ov["auto_total"], 5)
        self.assertEqual(ov["scored"], 3)
        self.assertEqual(ov["correct"], 2)
        self.assertEqual(ov["incorrect"], 1)
        self.assertEqual(ov["needs_judge"], 1)
        self.assertEqual(ov["unscoreable"], 3)
        self.assertAlmostEqual(ov["accuracy_scored"], 2 / 3)
        self.assertAlmostEqual(ov["accuracy_auto"], 2 / 5)
        self.assertEqual(ov["extra_prediction_ids"], ["extra-9999"])

    # Compound test 2: numeric_tol extraction, unspaced/LaTeX/markdown, unit safety, tolerances
    def test_02_numeric_tol_extraction_and_stated_units(self) -> None:
        def _num_item(iid: str, ref: str, unit: str, tol: dict) -> dict:
            return {
                "id": iid, "subject": "physics" if unit else "math", "difficulty": "basic",
                "prompt": "?", "reference": ref, "scoring": "numeric_tol",
                "tolerance": tol, "unit": unit, "source": "original",
            }

        rel1 = {"rel": 0.01}
        items = [
            _num_item("p-accel-syn", "9.8 m/s^2", "m/s^2", rel1),
            _num_item("p-accel-latex", "9.8 m/s^2", "m/s^2", rel1),
            _num_item("p-accel-wrong-exp", "9.8 m/s^2", "m/s^2", rel1),
            _num_item("p-speed-unspaced", "20 m/s", "m/s", rel1),
            _num_item("p-speed-latex-div", "20 m/s", "m/s", rel1),
            _num_item("p-speed-wrong-unit", "20 m/s", "m/s", rel1),
            _num_item("p-speed-missing-unit", "20 m/s", "m/s", rel1),
            _num_item("p-force-bold", "14 N", "N", rel1),
            _num_item("p-force-under", "14 N", "N", rel1),
            _num_item("p-force-word-cap", "14 N", "N", rel1),
            _num_item("p-force-boxed", "14 N", "N", rel1),
            _num_item("p-force-compound-rej", "14 N", "N", rel1),
            _num_item("p-dist-spaced-div-rej", "150 m", "m", rel1),
            _num_item("p-dist-latex-div-rej", "150 m", "m", rel1),
            _num_item("p-dist-squared-rej", "150 m", "m", rel1),
            _num_item("p-res-omega", "2 ohm", "ohm", rel1),
            _num_item("m-zero", "0", "", {"abs": 1e-6}),
            _num_item("m-lfrac", "-0.16666667", "", rel1),
            _num_item("m-sci-latex", "0.00015", "", rel1),
            _num_item("m-bare-p10", "1000", "", rel1),
            _num_item("m-nonumber", "10", "", {"abs": 1e-6}),
            _num_item("m-outoftol", "100", "", rel1),
        ]

        predictions = {
            "p-accel-syn": "First v1 = 4 m/s, v2 = 24 m/s, so a = 9.81 m/s².",
            "p-accel-latex": r"Therefore \(a = 9.8\text{ m/s}^2\).",
            "p-accel-wrong-exp": "9.8 m/s^-2",  # dimensionally wrong -> MUST reject!
            "p-speed-unspaced": "v = 4 + 16 = 20m/s",
            "p-speed-latex-div": r"$20\ \text{m}/\text{s}$",
            "p-speed-wrong-unit": "The speed is 72 km/h.",
            "p-speed-missing-unit": "The speed is 20.",
            "p-force-bold": "**14 N**",
            "p-force-under": "__14 N__",
            "p-force-word-cap": "14 Newtons",
            "p-force-boxed": r"$\boxed{14}$ N",
            "p-force-compound-rej": "14 N m",  # torque, NOT force -> MUST reject!
            "p-dist-spaced-div-rej": "150 m / s",  # speed, NOT distance -> MUST reject!
            "p-dist-latex-div-rej": r"$150\text{ m}/\text{s}$",
            "p-dist-squared-rej": "150 m squared",
            "p-res-omega": r"R_eq = 2.0 $\Omega$",
            "m-zero": "By symmetry the integral equals 0.0.",
            "m-lfrac": r"The coefficient is $-\frac{1}{6}$.",
            "m-sci-latex": r"The answer is $1.5 \times 10^{-4}$.",
            "m-bare-p10": "10^3",
            "m-nonumber": "I cannot compute this without a calculator.",
            "m-outoftol": "102.5",
        }

        res = score(items, predictions)
        pi = res["per_item"]

        for ok_id in (
            "p-accel-syn", "p-accel-latex", "p-speed-unspaced", "p-speed-latex-div",
            "p-force-bold", "p-force-under", "p-force-word-cap", "p-force-boxed",
            "p-res-omega", "m-zero", "m-lfrac", "m-sci-latex", "m-bare-p10",
        ):
            self.assertEqual(pi[ok_id]["status"], "correct", f"{ok_id}: {pi[ok_id]}")

        for bad_unit_id in (
            "p-accel-wrong-exp", "p-speed-wrong-unit", "p-force-compound-rej",
            "p-dist-spaced-div-rej", "p-dist-latex-div-rej", "p-dist-squared-rej",
        ):
            self.assertEqual(pi[bad_unit_id]["status"], "incorrect", f"{bad_unit_id}: {pi[bad_unit_id]}")
            self.assertEqual(pi[bad_unit_id]["reason"], "unit_mismatch", f"{bad_unit_id}: {pi[bad_unit_id]}")

        self.assertEqual(pi["p-speed-missing-unit"]["reason"], "missing_unit")
        self.assertEqual(pi["m-nonumber"]["status"], "unscoreable")
        self.assertEqual(pi["m-outoftol"]["reason"], "out_of_tolerance")
        self.assertAlmostEqual(pi["m-lfrac"]["extracted_value"], -1 / 6)
        self.assertAlmostEqual(pi["m-sci-latex"]["extracted_value"], 1.5e-4)

    # Compound test 3: end-to-end integration on eval/dev.jsonl + fail-closed schema checks
    @unittest.skipUnless(DEV_PATH.exists(), SEALED_MISSING)
    def test_03_dev_split_oracle_and_fail_closed(self) -> None:
        dev_items = load_jsonl(DEV_PATH)
        self.assertEqual(len(dev_items), 80)

        oracle_preds = {item["id"]: item["reference"] for item in dev_items}
        res = score(dev_items, oracle_preds)

        ov = res["overall"]
        expected_rubric = sum(1 for it in dev_items if it["scoring"] == "rubric")
        expected_auto = len(dev_items) - expected_rubric

        self.assertEqual(ov["total"], 80)
        self.assertEqual(ov["auto_total"], expected_auto)
        self.assertEqual(ov["scored"], expected_auto)
        self.assertEqual(ov["correct"], expected_auto)
        self.assertEqual(ov["incorrect"], 0)
        self.assertEqual(ov["needs_judge"], expected_rubric)
        self.assertEqual(ov["unscoreable"], 0)
        self.assertEqual(ov["accuracy_scored"], 1.0)
        self.assertEqual(ov["accuracy_auto"], 1.0)

        self.assertEqual(
            {s: d["total"] for s, d in res["per_subject"].items()},
            {"coding": 15, "design_rendering": 10, "math": 20, "physics": 15, "text": 20},
        )
        dr = res["per_subject"]["design_rendering"]
        self.assertEqual(dr["needs_judge"], 10)
        self.assertIsNone(dr["accuracy_scored"])
        self.assertIsNone(dr["accuracy_auto"])

        # Fail-closed validation checks (including corrupt tolerances and mismatched ref units)
        with self.assertRaises(TypeError):
            score(dev_items, ["not", "a", "dict"])  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            score([dev_items[0], dev_items[0]], oracle_preds)

        bad_items = [
            {"id": "b1", "subject": "math", "difficulty": "basic", "prompt": "?", "reference": "10", "scoring": "numeric_tol", "tolerance": {}, "unit": ""},
            {"id": "b2", "subject": "math", "difficulty": "basic", "prompt": "?", "reference": "10", "scoring": "numeric_tol", "tolerance": {"abs": True}, "unit": ""},
            {"id": "b3", "subject": "math", "difficulty": "basic", "prompt": "?", "reference": "10", "scoring": "numeric_tol", "tolerance": {"abs": float("nan")}, "unit": ""},
            {"id": "b4", "subject": "math", "difficulty": "basic", "prompt": "?", "reference": "10", "scoring": "numeric_tol", "tolerance": {"rel": float("inf")}, "unit": ""},
            {"id": "b5", "subject": "math", "difficulty": "basic", "prompt": "?", "reference": "10", "scoring": "numeric_tol", "tolerance": {"abs": -0.1}, "unit": ""},
            {"id": "b6", "subject": "math", "difficulty": "basic", "prompt": "?", "reference": "10", "scoring": "numeric_tol", "tolerance": {"relative": 0.01}, "unit": ""},
            {"id": "b7", "subject": "physics", "difficulty": "basic", "prompt": "?", "reference": "150 km", "scoring": "numeric_tol", "tolerance": {"rel": 0.01}, "unit": "m"},
        ]
        for bad in bad_items:
            with self.assertRaises(ValueError, msg=f"Failed to reject {bad['id']}"):
                score([bad], {bad["id"]: "10"})




class SpaceInsensitiveExactTest(unittest.TestCase):
    @unittest.skipUnless(BANK_PATH.exists(), SEALED_MISSING)
    def test_three_symbolic_items_ignore_spacing_only(self):
        items = {i["id"]: i for i in load_jsonl(pathlib.Path(__file__).with_name("bank.jsonl"))}
        for iid in ("math-0015", "math-0031", "math-0032"):
            ref = items[iid]["reference"]
            squeezed = "".join(ref.split())
            spaced = " ".join(squeezed)
            for pred in (ref, squeezed, spaced):
                r = score([items[iid]], {iid: pred})
                self.assertEqual(r["per_item"][iid]["score"], 1, (iid, pred, r["per_item"][iid]))
            wrong = squeezed + "1"
            self.assertEqual(score([items[iid]], {iid: wrong})["per_item"][iid]["score"], 0)
        # every other exact item keeps the old rule: an inserted space inside a word still fails
        other = next(i for i in items.values() if i["scoring"] == "exact" and i["id"] not in SPACE_INSENSITIVE_EXACT and len(i["reference"]) > 2)
        broken = other["reference"][:1] + " " + other["reference"][1:]
        self.assertEqual(score([other], {other["id"]: broken})["per_item"][other["id"]]["score"], 0)

if __name__ == "__main__":
    unittest.main()


class PromptEchoTest(unittest.TestCase):
    """A repeated question must not earn credit from the question's own numbers."""

    def test_echo_is_not_an_answer(self):
        prompt = ("Evaluate the definite integral of x^2 dx from x = 0 to x = 1. "
                  "Give your answer as a number.")
        def item(iid, ref):
            return {"id": iid, "subject": "math", "difficulty": "basic", "prompt": prompt,
                    "reference": ref, "scoring": "numeric_tol", "tolerance": {"rel": 0.01},
                    "unit": "", "source": "original"}
        items = [item("echo-numbered", "1"), item("echo-then-answer", "0.3333"),
                 item("plain-answer", "0.3333"), item("echo-spacing", "1")]
        preds = {
            # The failure seen in the C9 dev run: a list number, then the question verbatim.
            "echo-numbered": "1. " + prompt,
            "echo-then-answer": prompt + "\nThe answer is 1/3.",
            "plain-answer": "0.3333",
            "echo-spacing": "1.  " + prompt.replace(" ", "  "),
        }
        got = score(items, preds)["per_item"]
        self.assertEqual(got["echo-numbered"]["status"], "incorrect")
        self.assertEqual(got["echo-numbered"]["reason"], "prompt_echo_only")
        self.assertEqual(got["echo-spacing"]["reason"], "prompt_echo_only")
        self.assertEqual(got["echo-then-answer"]["status"], "correct")
        self.assertEqual(got["plain-answer"]["status"], "correct")
