# Contract W4: stop at end-of-sequence, plus a chat mode, in the C runtime

Owner: Antigravity agent. Reviewer: Rook. Written 2026-12-20. **Starts only after W3 (int4) is verified,** since both edit `runtime/xlm.c`.

## Why

The main session found that `xlm --ids ... --steps 16 --temp 0` keeps generating after the model emits `<|eos|>`, so chat answers run on into a new "document". The chat template is in `train/sft/template.py`, with `prompt_ids()` as the reference.

## Files

- **You own:** everything inside `runtime/`.
- **Off limits:** every file outside `runtime/`. You may read `train/sft/template.py` and `tokenizer/`, but never write them.
- No new dependencies, no downloads, no network.

## Frozen

1. Every existing invocation (`--ids`, `--text`, `--encode-only`, `--encode-batch`, `--dump-logits`, and every existing flag combination) keeps byte-identical stdout, logits, and exit codes against `runtime/xlm_preW4`. Save that copy of the binary before you change anything. **Existing invocations do not start stopping at eos**: the main session's parity tests depend on them generating exactly `--steps` tokens.
2. The weight format, `export_xlm`, and all W2/W3 protections.

## Required

1. `--stop-eos`: an opt-in flag that ends generation right after the model samples `<|eos|>`. The eos token is printed in the `ids:` line, and the eos text is not printed. The eos id is looked up in the loaded vocab by its exact string `<|eos|>`. If `--stop-eos` is given but the vocab is missing, or has no `<|eos|>`, fail with a clear error and a nonzero exit. Never guess an id.
2. `--chat "<user text>"` (requires a vocab):
   - builds the prompt as `<|user|>` id, encode("\n"), encode(user text), encode("\n"), `<|assistant|>` id, encode("\n");
   - encodes the user text with specials **disabled**, so a literal `<|assistant|>` in the text stays plain text;
   - implies `--stop-eos`;
   - prints the generated assistant text, without role tokens or eos.

   Role ids are looked up by exact string in the vocab, with the same fail-closed rule as above. `--chat` combined with `--ids` or `--text` is an error.
3. Parity: for at least 200 user strings (including adversarial ones containing `<|user|>`, `<|assistant|>`, `<|eos|>`, empty-adjacent whitespace, emoji, and NUL-free control characters), the prompt ids `--chat` builds must equal `train.sft.template.prompt_ids(tok, text)` exactly. Use a tokenizer that has those specials, either an existing test vocab or one trained inside `runtime/` for the test only. Add a flag such as `--chat-ids-only` that prints the prompt ids without running the model, so this can be tested cheaply.
4. Stop behavior test: a tiny model whose weights force `<|eos|>` at a known step must stop exactly there with `--stop-eos`, and must run the full `--steps` without it.
5. Extend `runtime/fuzz.py` with `--chat` and `--stop-eos` cases: at least 10,000 under ASan/UBSan with 0 crashes, sanitizer reports, and timeouts.
6. Tests go in `runtime/test_runtime.py`, which must still run in 75 s or less. Log decisions in `runtime/DECISIONS.md` as `W4-D1`, `W4-D2`, and so on. Finish with `runtime/REPORT_W4.md`.

## Process rules

If anything in this contract is wrong or impossible, stop and write it in `runtime/DECISIONS.md`. Never change a frozen behavior.

## Addendum (Rook, 2026-12-20 22:03, before start)

- The tokenizer now has 16 special tokens (D23): the original 5, then `<|calc|>`, `<|result|>`, `<|end_calc|>`, then `<|reserved_0|>` … `<|reserved_7|>`. Always look up special ids by exact string; never assume a count or a position.
- In `--chat` output, any generated special other than `<|eos|>` (for example `<|calc|>`) is printed as its literal string. Evaluating calculator calls is **not** part of W4; it comes later as W6.
- The baseline for every frozen comparison is the current W3-verified `runtime/xlm`: save it as `runtime/xlm_preW4`.
