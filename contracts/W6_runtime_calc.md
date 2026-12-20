# Contract W6: calculator tool in the C runtime (D23)

Owner: Antigravity agent. Reviewer: Rook. Written 2026-12-20. **Starts only after W4 is verified** (same file, `runtime/xlm.c`).

## Reference (read-only for you)

- `calc/calc.py`: grammar, limits (`MAX_LEN` 200 chars, `MAX_DEPTH` 32, `|x| <= 1e300` checked after every operation), error rules, and exact result formatting, all in its docstring. **The C evaluator must give the identical result string for every input.**
- `calc/vectors.jsonl`: 77 `{input, output}` pairs, and `calc/test_calc.py`.
- `train/sft/template.py` `tool_output()`: the inference-loop rule. When the model emits `<|result|>`, the expression is the decoded text since the last `<|calc|>`. If there's no open `<|calc|>`, or an `<|end_calc|>` or another `<|result|>` lies in between, the result is `"error"`. Append encode(result) (specials disabled) followed by `<|end_calc|>`, then continue generating.

## Files

- **You own:** everything inside `runtime/`.
- **Off limits:** everything outside `runtime/`, including `calc/`, `train/`, `evaluate/`, and `tokenizer/`. Read them, never write them. No new dependencies, no downloads, no network.

## Frozen

1. Every existing invocation, including W4's `--stop-eos`, `--chat`, and `--chat-ids-only`, stays byte-identical to `runtime/xlm_preW6` (save it before any change) **when the tool isn't enabled**.
2. The weight and vocab formats, `export_xlm`, and all W2/W3/W4 protections.

## Required

1. **`calc_eval(const char *expr, char *out, size_t outsz)`** in a new `runtime/calc.h`:
   - a hand-written parser over exactly the reference grammar: no `system`, no `eval`, no dynamic code, and no recursion deeper than `MAX_DEPTH`;
   - IEEE-754 double, with the same libm calls as the reference: `pow`, `log`, `log10`, `log2`, `sin`, and so on;
   - factorial as the ascending product `1*2*...*n` in double, valid for integers 0..170, with the 1e300 check after every multiply;
   - `cbrt` as `copysign(pow(fabs(x), 1.0/3.0), x)` (and 0 for 0);
   - formatting: `"error"`; or the integer with no decimal point when `x` is integral and `|x| < 1e15` (`-0` gives `"0"`); otherwise `snprintf("%.10g")`.
2. **`--calc`**: an opt-in flag that enables the tool loop exactly as `tool_output()` defines it.
   - Tool tokens (the appended result ids and `<|end_calc|>`) don't count toward `--steps`.
   - More than **16** calls in one generation stops generation with a clear stderr note.
   - `--chat` with `--calc` is the normal way to use it.
   - Special ids are looked up by exact string in the vocab, failing closed if any of `<|calc|>`, `<|result|>`, `<|end_calc|>` is missing.
3. **`--calc-eval "<expr>"`**: prints `calc_eval`'s result and exits (no model needed), for parity tests.
4. **Parity:**
   - all 77 `calc/vectors.jsonl` pairs are identical;
   - at least **20,000 generated expressions** (random grammar walks plus adversarial ones: deep nesting at 31/32/33, length 199/200/201, overflow at the 1e300 boundary, factorial 165–171, tiny and huge exponents, `-0`, `0^0`, `(-8)^(1/3)`, unknown names, unbalanced parentheses, trailing garbage, unicode digits, tabs and newlines) give C output byte-identical to `calc.calc()` in Python on this machine;
   - and the tool loop: for at least 200 synthetic generated-id sequences, the ids appended by C equal `tool_output()`, including the no-open-call and nested-marker cases.
5. **Fuzz:** extend `runtime/fuzz.py` with at least 20,000 `--calc-eval` cases plus 2,000 `--calc` generation cases under ASan/UBSan, with 0 crashes, sanitizer reports, and timeouts.
6. **Cross-platform note:** libm results can differ in the last bit between macOS, glibc, and the Windows CRT, and `%.10g` hides most of that. Report any parity vector whose double result sits within 1 ulp of a `%.10g` rounding boundary, so W5 knows what to re-check on x86.
7. Tests go in `runtime/test_runtime.py` (75 s or less in total). Log decisions in `runtime/DECISIONS.md` as `W6-D1`, `W6-D2`, and so on. Finish with `runtime/REPORT_W6.md`.

## Process rules

If the reference itself is ambiguous or wrong, stop and write it down in `runtime/DECISIONS.md`. Never change `calc/`; it belongs to the main session.
