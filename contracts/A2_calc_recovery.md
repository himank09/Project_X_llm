# Contract A2: calculator error-recovery examples (D40)

Owner: Antigravity agent, then Rook. Status: done 2026-12-21, built by Rook after two Antigravity runs produced
nothing (REPORT_A2.md). The prompt-overlap rule (3) was replaced by a no-duplicate-prompts check; see DECISIONS.md A2.

## Why
In the fine-tuning data, 0 of 26,846 calculator calls return an error, so the model has never seen what to do when
the calculator answers `error`. At inference the runtime feeds `error` back to it, and its behavior there is
undefined: it may loop to the 16-call cap or invent a number. These ~200 examples teach recovery.

## Files you own (create only these)
- `sft_data/authored/calc_recovery.jsonl`: the examples.
- `sft_data/authored/tools/gen_calc_recovery.py`: the generator that writes them, deterministic with a fixed seed.
- `sft_data/authored/tools/check_calc_recovery.py`: a checker (rules below) that exits non-zero on any violation.
- A `## A2` section appended to `sft_data/authored/DECISIONS.md`, and `sft_data/authored/REPORT_A2.md`.

## Off limits
Everything else. In particular: `sft_data/prepare.py`, `train/`, `calc/`, the existing `.jsonl` files and tools in
`sft_data/authored/` (you may import `tools/common.py`'s `write_jsonl` / `load_jsonl`, but not edit it), `eval/`,
`runs/`, `data/`. Never read `runs/m110/`, `~/.ssh`, `.env*`, or any key file. No git. No network.
**Never open, read, or copy from `eval/bank.jsonl`, `eval/dev.jsonl`, `eval/report.jsonl`, or the held-out files**
(`heldout_*.jsonl`). The examples must not resemble eval questions.

## Row format (exactly as in physics.jsonl)
```json
{"id": "calcrec-00001", "messages": [{"role": "user", "content": "..."},
  {"role": "assistant", "content": ["text", {"calc": "BAD EXPR", "train": false}, "text noticing the error",
                                    {"calc": "FIXED EXPR"}, "text ... Answer: ..."]}],
 "kind": "normal", "source": "authored-a2",
 "meta": {"error_type": "...", "recovery": "reformulate|no_tool", "answer_expr": "...", "answer_unit": "..."}}
```
- A calculator step is `{"calc": expr}`. **The failing step must carry `"train": false`**, so the model sees it as
  context but isn't trained to write it. A `train: false` step must evaluate to `error`, which the template enforces.
- **Never write the calculator's result in the text yourself.** The template inserts the real result
  (`calc.calc.calc(expr)`) after each step. Your prose after a step may refer to it ("that gives the speed").
- `meta.answer_expr`: an expression `calc.calc.calc` evaluates to the final answer, for `reformulate` rows. Omit it
  for `no_tool` rows whose answer isn't a number (for example, "no real solution").

## What to cover (~200 rows; counts may vary by ±5)
Calculator grammar and errors are in the docstring of `calc/calc.py`. Read it. Each row's failing expression must
truly return `error` for the stated reason.

| error_type | ~rows | Example failure | Typical recovery |
|---|---|---|---|
| `syntax` | 45 | missing bracket, doubled operator, trailing operator | reformulate |
| `notation` | 40 | units in the expression (`9.81 m/s^2`), thousands commas (`1,200`), `×` or `÷`, `factorial(5)` instead of `5!`, `%`, `mod`, a variable name like `x` | reformulate |
| `division_by_zero` | 30 | a setup that divides by a zero quantity | spot the setup error and reformulate, or explain the quantity is undefined (no_tool) |
| `domain` | 30 | `sqrt(-4)`, `ln(0)`, `asin(1.5)` | explain the meaning (for example "no real solution", or the setup is wrong) and fix or answer without the tool |
| `overflow` | 30 | a result over 1e300, a factorial over 170, an input over 200 characters | rewrite with logs or scientific notation, or split into steps |
| `repeated_failure` | 25 | two failed attempts, then success, or two failures then answering without the tool | at most 2 failed calls before recovering; never loop |

Rules for every row:
1. The assistant **notices the error in plain words** right after the failed step ("The calculator returned an
   error because…") and says what it changes. It never ignores the error and never states a number the calculator
   didn't produce, unless it's simple exact arithmetic it explains.
2. **At most 2 failed steps per row**, and every row ends with an answer or a clear statement of why there is none.
3. **College coursework topics:** physics, chemistry, statistics, calculus, finance, and engineering. Vary wording,
   numbers, and topics; no two user prompts may share more than 60% of their words.
4. **Short:** the whole row must render to at most 900 tokens with `train/sft/template.py` and
   `data/shards/tokenizer.json`.
5. ASCII-safe text except where `×` or `÷` is the point of a notation example.

## Checker (`check_calc_recovery.py`) must verify and print counts for
- every row renders through `train.sft.template.render` without error, at 900 tokens or fewer;
- each row has 1–2 `train: false` steps, each evaluating to `error`, and at least one later trained step evaluating
  to a non-error, except `no_tool` rows, which need none;
- for `reformulate` rows, `calc(meta.answer_expr)` equals the result of the last trained step;
- ids are unique and sequential, and keys and kinds are exactly as specified;
- the 60% prompt-overlap rule holds pairwise;
- the counts per `error_type`.

## Report
`REPORT_A2.md`: the commands, checker output, counts per error type, and 6 sample rows verbatim (one per type),
rendered with `readable()` so each step shows as `expression = result`. Log decisions under `## A2` in
`sft_data/authored/DECISIONS.md`. Stop when done.
