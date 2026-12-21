"""Count answers that failed only because of a known scoring quirk (D44).

The model card discloses two quirks in the frozen scorer, and promises the release
reports count how many answers each one cost:

  1. `exact` scoring is punctuation-strict. `eval/score.py:_normalize_exact` folds
     case and collapses whitespace, nothing more -- so "x = 5." against a reference
     of "x = 5" is scored incorrect.
  2. A `numeric_tol` answer missing its unit is incorrect even when the number is
     right. The scorer returns on the unit check BEFORE comparing the number, so a
     unit-failed record carries no verdict about the value at all. That is why this
     module recomputes the tolerance itself for those records rather than reading a
     field: the field does not exist.

**Scoring is not changed and these counts never alter a score.** They sit beside the
score, so a reader can tell "the model got this wrong" from "the scorer wanted a
period". Both counts are deliberately an UPPER bound on quirk cost: an answer that
would pass looser punctuation may still be wrong in substance, which is why
`punctuation_only` reports ids for reading and not just a number.

The tolerance and unit logic is imported from eval/score.py rather than
reimplemented. If those helpers change shape, test_quirk_counts fails loudly instead
of this module quietly counting something else.
"""

from __future__ import annotations

import json
import pathlib
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Iterable, Mapping

ROOT = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.score import (  # noqa: E402
    SPACE_INSENSITIVE_EXACT,
    _check_stated_unit,
    _extract_last_number_and_tail,
    _normalize_exact,
    _normalize_exact_nospace,
    _parse_reference_value,
    _validate_tolerance,
)

UNIT_FAIL_REASONS = frozenset({"missing_unit", "unit_mismatch"})


class QuirkError(RuntimeError):
    """Raised when a count cannot be computed, rather than reported as zero."""


def _strip_punctuation(text: str) -> str:
    """Drop punctuation and symbols, then normalize as the scorer does.

    Unicode-aware on purpose: a model writing "x = 5." with a full-width period, or
    an en dash in a range, is the same quirk as an ASCII one. Digits, letters and
    whitespace survive; P* (punctuation) and S* (symbols) do not.
    """
    kept = "".join(
        " " if unicodedata.category(c)[0] in {"P", "S"} else c
        for c in unicodedata.normalize("NFKC", text)
    )
    return " ".join(kept.split()).casefold()


def punctuation_only(items: Iterable[Mapping], predictions: Mapping[str, str]) -> dict:
    """Exact-scored answers that are wrong ONLY because of punctuation.

    Counted per subject, with ids, so the figure can be read rather than trusted.
    """
    hits: list[str] = []
    per: Counter = Counter()
    considered = 0
    for it in items:
        if it.get("scoring") != "exact":
            continue
        pred = predictions.get(it["id"])
        if not isinstance(pred, str) or not pred.strip():
            continue
        considered += 1
        norm = _normalize_exact_nospace if it["id"] in SPACE_INSENSITIVE_EXACT else _normalize_exact
        if norm(pred) == norm(it["reference"]):
            continue  # already correct; the quirk cost nothing here
        if _strip_punctuation(pred) == _strip_punctuation(it["reference"]):
            hits.append(it["id"])
            per[it.get("subject", "?")] += 1
    return {"count": len(hits), "by_subject": dict(per), "ids": hits,
            "exact_items_answered": considered}


def unit_only(items: Iterable[Mapping], predictions: Mapping[str, str]) -> dict:
    """Numeric answers whose VALUE is within tolerance but whose unit failed.

    The scorer never reaches the tolerance check on these, so the comparison is
    redone here with the scorer's own helpers.
    """
    hits: list[str] = []
    per: Counter = Counter()
    considered = 0
    for it in items:
        if it.get("scoring") != "numeric_tol":
            continue
        pred = predictions.get(it["id"])
        if not isinstance(pred, str) or not pred.strip():
            continue
        considered += 1
        stated_unit = it.get("unit", "") or ""
        if not stated_unit:
            continue  # dimensionless: the quirk cannot apply
        pred_val, tail, err = _extract_last_number_and_tail(pred)
        if err is not None or pred_val is None:
            continue  # unscoreable for a different reason
        unit_ok, _ext, reason = _check_stated_unit(tail, stated_unit)
        if unit_ok or reason not in UNIT_FAIL_REASONS:
            continue
        try:
            abs_tol, rel_tol = _validate_tolerance(it["id"], it.get("tolerance"))
            ref_val = _parse_reference_value(it["id"], it["reference"], stated_unit)
        except Exception as e:  # a malformed item must not be silently skipped
            raise QuirkError(f"{it['id']}: cannot recompute tolerance: {e}") from e
        allowed = max(abs_tol, rel_tol * abs(ref_val))
        eps = 1e-12 * allowed if allowed > 0.0 else 0.0
        if abs(pred_val - ref_val) <= allowed + eps:
            hits.append(it["id"])
            per[it.get("subject", "?")] += 1
    return {"count": len(hits), "by_subject": dict(per), "ids": hits,
            "numeric_items_answered": considered}


def quirk_counts(items: Iterable[Mapping], predictions: Mapping[str, str]) -> dict:
    """Both counts, for a release report to print beside the score."""
    items = list(items)
    if not items:
        raise QuirkError("no items given -- refusing to report zero quirk cost for an empty set")
    p = punctuation_only(items, predictions)
    u = unit_only(items, predictions)
    return {
        "punctuation_only_failures": p,
        "unit_only_failures": u,
        "note": ("Upper bounds: an answer counted here would pass the relaxed check, "
                 "which does not make it right in substance. Scoring is unchanged."),
    }


def main(argv: list[str] | None = None) -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Count answers that failed only on a scoring quirk.")
    ap.add_argument("--items", required=True, help="eval bank or split jsonl")
    ap.add_argument("--predictions", required=True, help="json mapping id -> answer")
    a = ap.parse_args(argv)
    items = [json.loads(l) for l in pathlib.Path(a.items).read_text(encoding="utf-8").splitlines() if l.strip()]
    preds = json.loads(pathlib.Path(a.predictions).read_text(encoding="utf-8"))
    out = quirk_counts(items, preds)
    for key in ("punctuation_only_failures", "unit_only_failures"):
        d = out[key]
        print(f"{key}: {d['count']}" + (f"  by subject {d['by_subject']}" if d["by_subject"] else ""))
        if d["ids"]:
            print(f"    ids: {', '.join(d['ids'])}")
    print(out["note"])


if __name__ == "__main__":
    main()
