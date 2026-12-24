"""Evaluation scorer for Contract E1 (`eval/`).

Public interface:
    score(items, predictions: dict[str, str]) -> dict
        Returns {"per_item": ..., "per_subject": ..., "overall": ...}.

Scoring rules:
  - `exact`: compares after normalizing whitespace and case only.
  - `numeric_tol`: extracts the last number in the answer, with unit handling
    for the stated unit only (no cross-unit conversions).
  - `rubric`: returns status `"needs_judge"` (`score=None`), never silently 0 or 1.
  - Unscoreable predictions (missing, non-string, empty, non-finite, or no
    extractable number for `numeric_tol`) are counted and reported explicitly,
    never dropped.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import json
import math
import pathlib
import re
import sys

VALID_SCORINGS = {"exact", "numeric_tol", "rubric"}

# Exact orthographic variants for each canonical SI unit used in the eval bank.
# Split into:
#   - case-sensitive SI symbols / algebraic unit forms
#   - case-insensitive spelled-out English unit words
# No cross-unit conversions are ever performed (e.g., km/h is never converted to m/s).
UNIT_SYMBOLS: dict[str, tuple[str, ...]] = {
    "m": ("m",),
    "s": ("s",),
    "kg": ("kg",),
    "m/s": ("m/s", "m / s", "m/sec", "m s^-1", "m s^{-1}", "m s⁻¹", "m·s^-1", "m·s^{-1}", "m·s⁻¹", "m*s^-1", "m*s^{-1}"),
    "m/s^2": ("m/s^2", "m/s^{2}", "m/s²", "m/s**2", "m / s^2", "m / s²", "m s^-2", "m s^{-2}", "m s⁻²", "m·s^-2", "m·s^{-2}", "m·s⁻²", "m*s^-2", "m*s^{-2}"),
    "N": ("N",),
    "J": ("J",),
    "W": ("W",),
    "V": ("V",),
    "A": ("A",),
    "ohm": ("Ω", r"\Omega"),
    "Hz": ("Hz",),
    "Pa": ("Pa",),
    "C": ("C",),
    "K": ("K",),
    "rad/s": ("rad/s", "rad / s", "rad s^-1", "rad s^{-1}", "rad s⁻¹", "rad·s^-1"),
    "N*m": ("N*m", "N·m", "N m", "N-m"),
    "kg*m/s": ("kg*m/s", "kg·m/s", "kg m/s"),
    "m^2": ("m^2", "m^{2}", "m²"),
    "m^3": ("m^3", "m^{3}", "m³"),
}

UNIT_WORDS: dict[str, tuple[str, ...]] = {
    "m": ("meter", "meters", "metre", "metres"),
    "s": ("sec", "secs", "second", "seconds"),
    "kg": ("kilogram", "kilograms"),
    "m/s": ("meters per second", "metres per second", "meter per second", "metre per second"),
    "m/s^2": ("meters per second squared", "metres per second squared", "meter per second squared"),
    "N": ("newton", "newtons"),
    "J": ("joule", "joules"),
    "W": ("watt", "watts"),
    "V": ("volt", "volts"),
    "A": ("amp", "amps", "ampere", "amperes"),
    "ohm": ("ohm", "ohms"),
    "Hz": ("hertz",),
    "Pa": ("pascal", "pascals"),
    "C": ("coulomb", "coulombs"),
    "K": ("kelvin", "kelvins"),
    "rad/s": ("radians per second", "radian per second"),
    "N*m": ("newton-meter", "newton-meters", "newton meter", "newton meters"),
    "kg*m/s": ("kilogram meters per second",),
    "m^2": ("square meter", "square meters", "square metre", "square metres"),
    "m^3": ("cubic meter", "cubic meters", "cubic metre", "cubic metres"),
}

# Exponents attached to unit letters, \text{...}/\mathrm{...} blocks, or parenthesized
# alphabetic units like (m/s)^2 so exponent digits are never misread as the answer.
_UNIT_EXPONENT_RE = re.compile(
    r"(?:[A-Za-z]|\\(?:text|mathrm|operatorname|unit|units)\{[^{}]*\}|\([A-Za-z/·*\s]+\))"
    r"(?P<exp>(?:\*\*|\^)\{?[+-]?\d+\}?)"
)

# Standalone numeric expressions (allows unspaced trailing unit letters like "20m/s"
# and markdown wrappers like "__14 N__", while rejecting variable identifiers like x1, v_2):
#   1) LaTeX fraction: [+-]?\frac{num}{den} (\dfrac, \tfrac)
#   2) Simple ASCII fraction: num/den (rejecting chained a/b/c)
#   3) Bare power of 10: [+-]?10^k or 10**k
#   4) Mantissa (int, thousands-grouped int, decimal) + optional e-notation or x 10^k / \times 10^k
_NUMBER_RE = re.compile(
    r"(?:"
    r"(?P<lfrac_sign>[+-])?\\(?:d|t)?frac\s*\{\s*(?P<lfrac_num>[+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*\}\s*\{\s*(?P<lfrac_den>[+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*\}"
    r"|"
    r"(?<![A-Za-z0-9./])(?<![A-Za-z0-9]_)"
    r"(?:"
    r"(?P<frac_num>[+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*/\s*(?P<frac_den>[+-]?(?:\d+(?:\.\d+)?|\.\d+))(?![0-9_^/])(?!\.\d)"
    r"|"
    r"(?P<bp10_sign>[+-])?10(?:\*\*|\^)\{?(?P<bp10_exp>[+-]?\d+)\}?(?![0-9_])(?!\.\d)"
    r"|"
    r"(?P<mantissa>[+-]?(?:\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+))"
    r"(?:(?P<e_exp>[eE][+-]?\d+)|\s*(?:\\times|\\cdot|[xX×*])\s*10(?:\*\*|\^)\{?(?P<p10_exp>[+-]?\d+)\}?)?"
    r"(?![0-9_])(?!\.\d)"
    r")"
    r")"
)

_LATEX_SPACE_RE = re.compile(r"\\(?:qquad|quad|[,;:! ])")
_LATEX_TEXT_WRAP_RE = re.compile(r"\\(?:text|mathrm|operatorname|unit|units)\s*\{([^{}]*)\}")
_LEADING_WRAPPER_RE = re.compile(r"^(?:\s|\\[)\]]|\$|\}|`|\*|_)+")

# Detect when a matched unit is actually part of a compound/different unit
# (e.g., "m/s", "m / s", "m*s", "m · s", "N m", "N-m", "m squared", "m s^-1", "m ²")
# without falsely rejecting closing markdown like "**14 N**" or prose like "14 N is...".
_UNIT_CONTINUATION_RE = re.compile(
    r"^(?:"
    r"[A-Za-z0-9/^²³⁻¹⁻²⁻³·Ωµμ]"
    r"|_[A-Za-z0-9]"
    r"|\s*[/·]\s*[A-Za-zΩµμ\\]"
    r"|\s*\*(?!\*)\s*[A-Za-zΩµμ\\]"
    r"|\s*[\^²³⁻¹⁻²⁻³]"
    r"|\s+(?:squared|cubed|per)\b"
    r"|\s+(?:m|s|kg|N|J|W|V|A|K|C|Hz|Pa|rad|mol|ohm)(?:[\^²³⁻¹⁻²⁻³*/\s.,;:!?)$}*_]|$)"
    r"|-(?:m|s|kg|N|meter|meters|metre|metres|second|seconds)\b"
    r")"
)

# Extract a candidate wrong unit token right after a number for diagnostics
_RAW_UNIT_TOKEN_RE = re.compile(
    r"^((?:\\)?[A-Za-zΩµμ°]+(?:(?:\*\*|\^)\{?[+-]?\d+\}?|[²³]|(?:[/·*][A-Za-zΩµμ]+(?:(?:\*\*|\^)\{?[+-]?\d+\}?|[²³])?))*)"
)


# Himank, 2026-12-20 (D19 review of eval/REPORT.md section 5, item 5): these symbolic items ignore ALL whitespace,
# so "(x - 2)(x - 3)" and "(x-2)(x-3)" score the same. Case is still ignored as for every exact item.
SPACE_INSENSITIVE_EXACT = frozenset({"math-0015", "math-0031", "math-0032"})


def _normalize_exact_nospace(text: str) -> str:
    return "".join(text.split()).casefold()


def _normalize_exact(text: str) -> str:
    """Normalize whitespace and case only."""
    return " ".join(text.strip().split()).casefold()


def _validate_tolerance(item_id: str, tol: object) -> tuple[float, float]:
    if not isinstance(tol, Mapping) or not tol:
        raise ValueError(f"{item_id}: numeric_tol requires a non-empty dict 'tolerance'")
    unknown = set(tol.keys()) - {"rel", "abs"}
    if unknown:
        raise ValueError(f"{item_id}: unknown tolerance key(s): {sorted(unknown)}")
    parsed: dict[str, float] = {}
    for key in ("abs", "rel"):
        if key not in tol:
            parsed[key] = 0.0
            continue
        raw = tol[key]
        if isinstance(raw, bool) or not isinstance(raw, (int, float)):
            raise ValueError(f"{item_id}: tolerance[{key!r}] must be a real number, got {raw!r}")
        val = float(raw)
        if not math.isfinite(val) or val < 0.0:
            raise ValueError(f"{item_id}: tolerance[{key!r}] must be finite and >= 0, got {raw!r}")
        parsed[key] = val
    return parsed["abs"], parsed["rel"]


def _parse_reference_value(item_id: str, reference: str, unit: str) -> float:
    ref = reference.strip().replace("\u2212", "-")
    if unit:
        if ref.endswith(unit):
            num_str = ref[: -len(unit)].strip()
            try:
                val = float(num_str)
            except ValueError as exc:
                raise ValueError(f"{item_id}: unparseable numeric reference {reference!r}") from exc
        else:
            val, tail, err = _extract_last_number_and_tail(ref)
            if err is not None or val is None:
                raise ValueError(f"{item_id}: unparseable numeric reference {reference!r}")
            unit_ok, ext_unit, _ = _check_stated_unit(tail, unit)
            if not unit_ok:
                raise ValueError(
                    f"{item_id}: reference {reference!r} does not match stated unit {unit!r} "
                    f"(found {ext_unit!r})"
                )
    else:
        try:
            val = float(ref)
        except ValueError as exc:
            raise ValueError(f"{item_id}: unparseable numeric reference {reference!r}") from exc
    if not math.isfinite(val):
        raise ValueError(f"{item_id}: non-finite numeric reference {reference!r}")
    return val


def _extract_last_number_and_tail(text: str) -> tuple[float | None, str, str | None]:
    """Extract the last standalone numeric value and the raw tail following it.

    Returns (value, tail, error_reason).
    """
    normalized = text.replace("\u2212", "-")
    masked_spans = [m.span("exp") for m in _UNIT_EXPONENT_RE.finditer(normalized)]

    def _overlaps_masked(start: int, end: int) -> bool:
        for ms, me in masked_spans:
            if start < me and end > ms:
                return True
        return False

    matches = [
        m for m in _NUMBER_RE.finditer(normalized) if not _overlaps_masked(m.start(), m.end())
    ]
    if not matches:
        return None, "", "no_number_found"

    last = matches[-1]
    tail = normalized[last.end() :]

    if last.group("lfrac_num") is not None:
        num = float(last.group("lfrac_num"))
        den = float(last.group("lfrac_den"))
        if den == 0.0:
            return None, tail, "division_by_zero"
        val = num / den
        if last.group("lfrac_sign") == "-":
            val = -val
    elif last.group("frac_num") is not None:
        num = float(last.group("frac_num"))
        den = float(last.group("frac_den"))
        if den == 0.0:
            return None, tail, "division_by_zero"
        val = num / den
    elif last.group("bp10_exp") is not None:
        try:
            val = 10.0 ** int(last.group("bp10_exp"))
            if last.group("bp10_sign") == "-":
                val = -val
        except OverflowError:
            return None, tail, "non_finite_number"
    else:
        mantissa_str = last.group("mantissa").replace(",", "")
        e_exp = last.group("e_exp")
        p10_exp = last.group("p10_exp")
        try:
            if e_exp:
                val = float(mantissa_str + e_exp)
            elif p10_exp:
                val = float(mantissa_str) * (10.0 ** int(p10_exp))
            else:
                val = float(mantissa_str)
        except (ValueError, OverflowError):
            return None, tail, "non_finite_number"

    if not math.isfinite(val):
        return None, tail, "non_finite_number"

    return val, tail, None


def _clean_unit_tail(tail: str) -> str:
    """Normalize LaTeX spacing/text wrappers and leading closing delimiters."""
    s = _LATEX_SPACE_RE.sub(" ", tail)
    # Unwrap \text{...}, \mathrm{...}, etc. (one pass is enough for standard LaTeX units)
    s = _LATEX_TEXT_WRAP_RE.sub(r"\1", s)
    s = _LEADING_WRAPPER_RE.sub("", s)
    return s


def _check_stated_unit(tail: str, stated_unit: str) -> tuple[bool, str, str]:
    """Check whether `tail` begins with the exact stated unit (no conversions).

    Returns (matched, extracted_unit, reason).
    """
    if not stated_unit:
        return True, "", "dimensionless"

    cleaned = _clean_unit_tail(tail)

    # 1. Case-sensitive SI symbols and algebraic forms (longest first)
    symbols = UNIT_SYMBOLS.get(stated_unit, (stated_unit,))
    for syn in sorted(symbols, key=len, reverse=True):
        if cleaned.startswith(syn):
            rest = cleaned[len(syn) :]
            if not _UNIT_CONTINUATION_RE.match(rest):
                return True, syn, "unit_match"

    # 2. Case-insensitive spelled-out English unit words (longest first)
    words = UNIT_WORDS.get(stated_unit, ())
    cleaned_lower = cleaned.lower()
    for word in sorted(words, key=len, reverse=True):
        if cleaned_lower.startswith(word):
            rest = cleaned[len(word) :]
            if not _UNIT_CONTINUATION_RE.match(rest):
                return True, cleaned[: len(word)], "unit_match"

    # 3. Diagnostic: distinguish wrong unit from missing unit
    m = _RAW_UNIT_TOKEN_RE.match(cleaned)
    if m:
        candidate = m.group(1)
        prose_stop = {
            "is", "are", "was", "were", "the", "a", "an", "and", "or", "in",
            "of", "to", "for", "at", "by", "as", "that", "which", "so", "therefore",
        }
        if candidate.lower() in prose_stop:
            return False, "", "missing_unit"
        return False, candidate, "unit_mismatch"

    return False, "", "missing_unit"


def _strip_prompt_echo(pred: str, prompt: object) -> tuple[str, bool]:
    """Remove every copy of the question from a prediction (whitespace-collapsed).

    A model that repeats the question would otherwise be scored on a number taken
    from the question itself (e.g. the "x = 1" upper limit of an integral).
    Returns (prediction_without_echo, echo_found).
    """
    if not isinstance(prompt, str) or not prompt.strip():
        return pred, False
    collapsed_pred = " ".join(pred.split())
    collapsed_prompt = " ".join(prompt.split())
    if collapsed_prompt not in collapsed_pred:
        return pred, False
    # A list number written in front of each copy ("1. <question>") is part of the
    # echo, not an answer.
    pattern = r"(?:^|(?<=\s))\d{1,3}[.)]\s*" + re.escape(collapsed_prompt)
    stripped = re.sub(pattern, " ", collapsed_pred)
    return stripped.replace(collapsed_prompt, " "), True


def _score_single_item(item: Mapping, predictions: Mapping) -> dict:
    item_id = item["id"]
    subject = item["subject"]
    difficulty = item.get("difficulty", "")
    scoring = item["scoring"]

    if scoring not in VALID_SCORINGS:
        raise ValueError(f"{item_id}: unsupported scoring mode {scoring!r}")

    # Validate item schema fail-closed regardless of whether prediction is present
    abs_tol = 0.0
    rel_tol = 0.0
    ref_val = 0.0
    stated_unit = ""
    if scoring == "numeric_tol":
        if "unit" not in item or not isinstance(item["unit"], str):
            raise ValueError(f"{item_id}: numeric_tol item missing str 'unit'")
        stated_unit = item["unit"]
        abs_tol, rel_tol = _validate_tolerance(item_id, item.get("tolerance"))
        ref_val = _parse_reference_value(item_id, item["reference"], stated_unit)

    base = {
        "id": item_id,
        "subject": subject,
        "difficulty": difficulty,
        "scoring": scoring,
        "status": "",
        "score": None,
        "reason": "",
        "extracted_value": None,
        "extracted_unit": None,
    }

    if item_id not in predictions:
        base["status"] = "unscoreable"
        base["reason"] = "missing_prediction"
        return base

    pred = predictions[item_id]
    if not isinstance(pred, str):
        base["status"] = "unscoreable"
        base["reason"] = "non_string_prediction"
        return base

    if not pred.strip():
        base["status"] = "unscoreable"
        base["reason"] = "empty_prediction"
        return base

    if scoring == "rubric":
        base["status"] = "needs_judge"
        base["reason"] = "rubric_requires_judge"
        return base

    if scoring == "exact":
        norm = _normalize_exact_nospace if item["id"] in SPACE_INSENSITIVE_EXACT else _normalize_exact
        if norm(pred) == norm(item["reference"]):
            base["status"] = "correct"
            base["score"] = 1.0
            base["reason"] = "exact_match"
        else:
            base["status"] = "incorrect"
            base["score"] = 0.0
            base["reason"] = "exact_mismatch"
        return base

    # scoring == "numeric_tol"
    answer_text, echoed = _strip_prompt_echo(pred, item.get("prompt"))
    pred_val, tail, err = _extract_last_number_and_tail(answer_text)
    if err is not None or pred_val is None:
        if echoed:
            # Only the question was repeated: no answer of the model's own.
            base["status"] = "incorrect"
            base["score"] = 0.0
            base["reason"] = "prompt_echo_only"
            return base
        base["status"] = "unscoreable"
        base["reason"] = err or "no_number_found"
        return base

    base["extracted_value"] = pred_val

    unit_ok, ext_unit, unit_reason = _check_stated_unit(tail, stated_unit)
    base["extracted_unit"] = ext_unit
    if not unit_ok:
        base["status"] = "incorrect"
        base["score"] = 0.0
        base["reason"] = unit_reason
        return base

    allowed = max(abs_tol, rel_tol * abs(ref_val))
    eps = 1e-12 * allowed if allowed > 0.0 else 0.0
    diff = abs(pred_val - ref_val)

    if diff <= allowed + eps:
        base["status"] = "correct"
        base["score"] = 1.0
        base["reason"] = "within_tolerance"
    else:
        base["status"] = "incorrect"
        base["score"] = 0.0
        base["reason"] = "out_of_tolerance"
    return base


def _aggregate(records: list[dict]) -> dict:
    total = len(records)
    correct = sum(1 for r in records if r["status"] == "correct")
    incorrect = sum(1 for r in records if r["status"] == "incorrect")
    needs_judge = sum(1 for r in records if r["status"] == "needs_judge")
    unscoreable = sum(1 for r in records if r["status"] == "unscoreable")
    scored = correct + incorrect
    auto_total = sum(1 for r in records if r["scoring"] != "rubric")

    assert correct + incorrect + needs_judge + unscoreable == total

    return {
        "total": total,
        "auto_total": auto_total,
        "scored": scored,
        "correct": correct,
        "incorrect": incorrect,
        "needs_judge": needs_judge,
        "unscoreable": unscoreable,
        "accuracy_scored": (correct / scored) if scored > 0 else None,
        "accuracy_auto": (correct / auto_total) if auto_total > 0 else None,
    }


def score(items: Iterable[Mapping], predictions: Mapping[str, str]) -> dict:
    """Score model predictions against an iterable of E1 eval items.

    Returns:
        {
            "per_item": {item_id: {...}, ...},
            "per_subject": {subject: {...}, ...},
            "overall": {...},
        }
    """
    if not isinstance(predictions, Mapping):
        raise TypeError(f"predictions must be a mapping (dict), got {type(predictions).__name__}")

    item_list = list(items)
    seen_ids: set[str] = set()
    per_item: dict[str, dict] = {}
    records: list[dict] = []
    by_subject: dict[str, list[dict]] = {}
    by_difficulty: dict[str, list[dict]] = {}

    for item in item_list:
        iid = item["id"]
        if iid in seen_ids:
            raise ValueError(f"Duplicate item ID in items: {iid!r}")
        seen_ids.add(iid)

        rec = _score_single_item(item, predictions)
        per_item[iid] = rec
        records.append(rec)
        by_subject.setdefault(rec["subject"], []).append(rec)
        by_difficulty.setdefault(rec["difficulty"], []).append(rec)

    per_subject = {subj: _aggregate(recs) for subj, recs in sorted(by_subject.items())}
    overall = _aggregate(records)
    overall["by_difficulty"] = {
        diff: _aggregate(recs) for diff, recs in sorted(by_difficulty.items())
    }
    overall["extra_prediction_ids"] = sorted(
        k for k in predictions.keys() if k not in seen_ids
    )

    return {
        "per_item": per_item,
        "per_subject": per_subject,
        "overall": overall,
    }


def load_jsonl(path: str | pathlib.Path) -> list[dict]:
    items: list[dict] = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if stripped:
                items.append(json.loads(stripped))
    return items


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print("Usage: python eval/score.py <items.jsonl> <predictions.json>", file=sys.stderr)
        raise SystemExit(2)
    items = load_jsonl(args[0])
    with open(args[1], "r", encoding="utf-8") as f:
        preds = json.load(f)
    result = score(items, preds)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
