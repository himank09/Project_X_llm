"""Shared helpers for Contract A1 authored SFT data generation and verification."""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AUTHORED_DIR = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from calc.calc import calc, evaluate  # noqa: E402

EVAL_FILES = [
    ROOT / "eval" / "bank.jsonl",
    ROOT / "eval" / "dev.jsonl",
    ROOT / "eval" / "report.jsonl",
]

WORD_RE = re.compile(r"[a-z0-9]+")


def norm(text: str) -> str:
    """Whitespace- and case-normalization matching train/sft/sft.py::_norm."""
    return " ".join(text.split()).casefold()


def ngrams_ws(text: str, n: int = 8) -> set[tuple[str, ...]]:
    """N-grams over lowercased whitespace-delimited tokens."""
    toks = text.casefold().split()
    if len(toks) < n:
        return set()
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def ngrams_alnum(text: str, n: int = 8) -> set[tuple[str, ...]]:
    """N-grams over lowercased alphanumeric word tokens."""
    toks = WORD_RE.findall(text.casefold())
    if len(toks) < n:
        return set()
    return {tuple(toks[i : i + n]) for i in range(len(toks) - n + 1)}


def is_safe_3sf(val: float) -> bool:
    """True if val is finite, nonzero, and safely away from a 3-sig-fig half-way rounding boundary."""
    if not math.isfinite(val) or val == 0.0:
        return False
    av = abs(val)
    if av < 1e-18 or av > 1e18:
        return False
    exp = math.floor(math.log10(av))
    scaled = av / (10.0 ** (exp - 2))  # in [100, 1000)
    frac = scaled - math.floor(scaled)
    return not (0.44 <= frac <= 0.56)


def format_3sf(val: float) -> str:
    """Format a float to 3 significant figures cleanly so float(s) == float(f'{val:.3g}')."""
    s = f"{val:.3g}"
    v = float(s)
    av = abs(v)
    if v == 0.0:
        return "0"
    if 100.0 <= av < 1e5 and v == math.floor(v):
        return str(int(v))
    if 1e-3 <= av < 1e5 and "e" not in s and "E" not in s:
        return s
    return s


def round_3sf_float(val: float) -> float:
    return float(f"{val:.3g}")


def calc_checked(expr: str) -> str:
    """Run calc.calc(expr) and fail loudly on 'error'."""
    out = calc(expr)
    if out == "error":
        raise ValueError(f"calc returned 'error' for expression: {expr!r}")
    return out


def verify_answer_3sf(answer_expr: str, stated_str: str) -> bool:
    """Check calc(answer_expr) rounded to 3 sig figs equals float(stated_str)."""
    raw = calc(answer_expr)
    if raw == "error":
        return False
    expected = round_3sf_float(float(raw))
    try:
        got = float(stated_str)
    except ValueError:
        return False
    return got == expected


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for r in rows:
            line = json.dumps(r, ensure_ascii=False)
            # U+2028/U+2029 are legal inside JSON strings, but str.splitlines() breaks on them, so a reader
            # would see a record split in two. Escape them, and fail closed if any line-break character survives.
            line = line.replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
            if len(line.splitlines()) != 1:
                raise ValueError(f"{path}: a record still contains a line-break character after escaping")
            f.write(line + "\n")


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").split("\n"):
        if line.strip():
            rows.append(json.loads(line))
    return rows


def assistant_raw_text(content) -> str:
    """Extract plain text from assistant content (str or list of str/{'calc': expr})."""
    if isinstance(content, str):
        return content
    parts = []
    for p in content:
        if isinstance(p, str):
            parts.append(p)
        else:
            expr = p["calc"]
            parts.append(f"{expr} = {calc(expr)}")
    return "".join(parts)


def load_eval_corpus() -> tuple[set[str], set[tuple[str, ...]], set[tuple[str, ...]]]:
    """Load normalized eval prompts and 8-grams (ws + alnum) from eval prompt & reference."""
    eval_prompts_norm: set[str] = set()
    eval_ngrams_ws: set[tuple[str, ...]] = set()
    eval_ngrams_alnum: set[tuple[str, ...]] = set()
    for p in EVAL_FILES:
        if not p.exists():
            raise FileNotFoundError(f"Missing eval file: {p}")
        for row in load_jsonl(p):
            pr = row["prompt"]
            ref = row.get("reference", "")
            eval_prompts_norm.add(norm(pr))
            eval_ngrams_ws |= ngrams_ws(pr, 8)
            eval_ngrams_alnum |= ngrams_alnum(pr, 8)
            if isinstance(ref, str) and ref:
                eval_ngrams_ws |= ngrams_ws(ref, 8)
                eval_ngrams_alnum |= ngrams_alnum(ref, 8)
    return eval_prompts_norm, eval_ngrams_ws, eval_ngrams_alnum
