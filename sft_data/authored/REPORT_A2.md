# A2: calculator error-recovery examples (D40)

Built by Rook. Antigravity's two attempts produced nothing: the first ended its run on a progress message, and the
second was stopped by its own content-safety filter 4 times while reading the calculator and template files.

## Commands

```sh
.venv/bin/python -m sft_data.authored.tools.gen_calc_recovery     # writes calc_recovery.jsonl (seed 20261221)
.venv/bin/python -m sft_data.authored.tools.check_calc_recovery   # exits non-zero on any violation
```

## Checker output

```
rows: 198
by error type: division_by_zero 30, domain 30, notation 39, overflow 30, repeated_failure 24, syntax 45
by recovery: reformulate 166, no_tool 32
tokens per row: min 116, median 154, max 796
PASSED
```

`calc_recovery.jsonl` SHA-256: `c61990763df08d6ad5b2ddf8ea796e081fd89d7076167e588ef39bf8937442ad`

## What's in it

- **syntax (45):** a missing or unmatched bracket, a doubled operator, or a dangling operator; the expression is fixed.
- **notation (39):** `×` or `÷`, the answer's unit typed into the expression, thousands commas, or an `= x` equation.
- **division_by_zero (30):** 18 setup mistakes (a time or coordinate subtracted from itself), fixed; 12 genuinely
  undefined slopes of vertical lines, answered without the tool.
- **domain (30):** 10 sign mistakes in a free-fall time, fixed; 10 total internal reflections (asin of more than 1),
  explained with the critical angle; 10 quadratics with negative discriminants, answered as no real solutions.
- **overflow (30):** growth factors and exp() values too large to hold, rewritten as base-10 exponents; sums over the
  200-character input limit, split into halves.
- **repeated_failure (24):** two failed calls, then a corrected one.

Every failed call is a `"train": false` step: the model sees it and the `error` result as context, but isn't
trained to write it. Every row names the error in words, says what changes, and ends with an `Answer:` line. No
number in the text comes from anywhere but the calculator's results or the problem.

## Checked by reading

Two random rows of each type were read rendered as the model sees them. That found two flaws, both fixed in the
generator: a unit attached to the wrong quantity (watts on a voltage), and negatives written as `16 - -5`.

## Not checked here

Decontamination against the eval bank: the fine-tuning rebuild (`sft_data/prepare.py`) runs its 13-gram tests on
these rows and drops and counts any that clash.
