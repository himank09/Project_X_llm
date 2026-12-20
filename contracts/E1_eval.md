# Contract E1: College eval bank (chunk C3)

- **Owner:** Antigravity drafts. Himank and Claude Code review before it's frozen.
- **Folder:** `eval/` (the only folder this chunk may write to)
- **Status:** confirmed by Himank on 2026-12-19
- **Off limits:** every other folder, and the shared docs (`PROJECT_NOTES.md`, `CHANGELOG.md`, `FILE_INDEX.md`). Report in `eval/REPORT.md`.

## What to build

A fixed bank of college-style prompts that we use to score every model checkpoint. The bank itself is the deliverable. Our model will be small, so the bank also measures basic skills, not just hard problems.

## Composition (160 items)

| Subject | Items | Mix |
|---|---|---|
| text (writing, summary, grammar, definitions) | 40 | half short-answer, half rubric |
| math (arithmetic, algebra, calculus basics) | 40 | mostly numeric |
| physics (intro mechanics, electricity, units) | 30 | mostly numeric with a unit |
| coding (Python: predict output, fix a bug, write a short function) | 30 | exact output or rubric |
| design rendering (write SVG, matplotlib, or Mermaid code for a described figure) | 20 | rubric |

Each subject has three difficulty levels: `basic` (40%), `intro` (40%), and `course` (20%).

## Format: JSONL, one item per line

```json
{"id": "math-0001", "subject": "math", "difficulty": "basic",
 "prompt": "...", "reference": "...",
 "scoring": "exact|numeric_tol|rubric",
 "tolerance": {"rel": 0.01}, "unit": "m/s",
 "rubric": ["point 1", "point 2"], "source": "original|<license + url>"}
```

- **`tolerance` and `unit`:** required when `scoring` is `numeric_tol`.
- **`rubric`:** required when `scoring` is `rubric`.
- **Verified answers:** every numeric or exact reference is checked by running code (Python or SymPy). The checking script is committed as `eval/verify_refs.py` and must exit 0. Don't trust a reference answer that came from an LLM.
- **Sources:** write original items, or use openly licensed ones (for example, OpenStax, CC-BY) with the license noted. Nothing copied from copyrighted textbooks or exam papers.

## Splits

- **`eval/dev.jsonl` (80 items):** used to look at outputs and make decisions.
- **`eval/report.jsonl` (80 items):** sealed. Used only to report final numbers, never to make decisions.
- Split stratified by subject and difficulty, with a fixed seed. The split script is `eval/split.py`.

## Scorer (`eval/score.py`)

- **Input and output:** `score(items, predictions: dict[id, str]) -> {per_item, per_subject, overall}`.
- **`exact`:** compares after normalizing whitespace and case only.
- **`numeric_tol`:** extracts the last number in the answer, with unit handling for the stated unit only.
- **`rubric`:** returns `needs_judge` for now, and is never silently scored 0 or 1.
- **Unscoreable predictions:** counted and reported, never dropped.
- **Tests:** `eval/test_score.py`, 1–3 compound tests running in under 75 s.

## Report back (`eval/REPORT.md`)

Counts per subject and difficulty (computed by script), the `verify_refs.py` output, 10 sample items for spot-checking, and anything uncertain.

## Done means

160 items with all references verified by code, splits written, the scorer and its tests passing with the real output pasted in, and nothing outside `eval/` changed. The bank isn't frozen until Himank reviews it.
