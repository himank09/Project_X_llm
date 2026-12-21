"""A stand-in eval bank, for tests that run where the real one is absent.

The eval questions are not published (D28), so a clean public clone has no
`eval/*.jsonl`. Four suites exercise gates that read the bank: C4's bank pin,
C8's decontamination refusal, and C9's sealed-split refusal. Skipping those
suites in CI would silence exactly the fail-closed paths most worth watching,
so they are pointed at this stand-in instead.

This is sound because every one of those gates compares a candidate against
*whatever bank it is given* — the real questions add no coverage. A full
checkout still tests against the real files; only a bankless tree falls back
here, and each suite says so in its own skip reason if it cannot.

The schema matches `eval/bank.jsonl`: id, subject, difficulty, scoring, prompt,
reference, source. Prompts are deliberately over 60 characters, because one SFT
test needs a long bank prompt to prove a wrapped prompt is still caught.
"""

from __future__ import annotations

import json
from pathlib import Path

#: Items that look like bank entries without being any real question.
_ITEMS: list[dict] = [
    {"id": "text-9001", "subject": "text", "difficulty": "easy", "scoring": "rubric",
     "prompt": "Summarize in two sentences why a placeholder fixture is not a real exam question.",
     "reference": "Any answer noting that the fixture exists only to exercise the gate.",
     "source": "fixture"},
    {"id": "math-9002", "subject": "math", "difficulty": "easy", "scoring": "numeric_tol",
     "prompt": "Add the first four positive even integers together and report the total value.",
     "reference": "20", "source": "fixture"},
    {"id": "physics-9003", "subject": "physics", "difficulty": "medium", "scoring": "numeric_tol",
     "prompt": "A fixture mass of two kilograms accelerates at three metres per second squared; give the force.",
     "reference": "6", "source": "fixture"},
    {"id": "coding-9004", "subject": "coding", "difficulty": "medium", "scoring": "exact",
     "prompt": "Write a one-line expression returning the number of items in a list named fixture_values.",
     "reference": "len(fixture_values)", "source": "fixture"},
    {"id": "design_rendering-9005", "subject": "design_rendering", "difficulty": "hard", "scoring": "rubric",
     "prompt": "Describe, in words only, how a placeholder bar chart of three fixture categories should look.",
     "reference": "Any answer describing three bars, a labelled axis, and no legend.",
     "source": "fixture"},
]


def write_bank(directory: Path) -> dict[str, Path]:
    """Write bank/dev/report JSONL into *directory* and return their paths.

    The split mirrors the real one: dev and report are disjoint subsets of bank,
    so a test can take a "sealed" item from report and expect it to be refused.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    paths = {
        "bank": directory / "bank.jsonl",
        "dev": directory / "dev.jsonl",
        "report": directory / "report.jsonl",
    }
    _write(paths["bank"], _ITEMS)
    _write(paths["dev"], _ITEMS[:3])
    _write(paths["report"], _ITEMS[3:])
    return paths


def _write(path: Path, items: list[dict]) -> None:
    path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))


def bank_or_fixture(real_dir: Path, fallback_dir: Path) -> tuple[dict[str, Path], bool]:
    """Return the real eval files if they are all present, else a fresh fixture.

    The boolean says which was used, so a test can report that it ran against a
    stand-in rather than silently appearing to cover the real bank.
    """
    real = {n: Path(real_dir) / f"{n}.jsonl" for n in ("bank", "dev", "report")}
    if all(p.exists() for p in real.values()):
        return real, True
    return write_bank(fallback_dir), False
