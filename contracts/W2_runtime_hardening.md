# Contract W2: C7 runtime follow-ups (S1-E, S1-F, C text encoder, x86 SIMD)

- **Owner:** Antigravity, with Rook overseeing and verifying.
- **Approval:** Himank approved this on 2026-12-20, with the condition that nothing clashes with or duplicates other work.
- **Base:** contract W1 (`contracts/W1_runtime.md`) and the existing `runtime/`. **Read `runtime/DECISIONS.md` and `runtime/REPORT.md` first.**
- **Security items covered:** S1-E and S1-F in `SECURITY.md` section 6. Read that section, but don't edit `SECURITY.md`; Rook updates the statuses after verifying the work.

## Folders and frozen interfaces (this is what keeps us from clashing)

- **You write only:** `runtime/`. Keep `runtime/DECISIONS.md` (append W2 entries as `W2-D1`, `W2-D2`, and so on) and add `runtime/REPORT_W2.md`. Leave the W1 `REPORT.md` as it is.
- **Off limits:** everything else. That includes `model/`, `train/`, `prep/`, `data/`, `tokenizer/`, `eval/`, `contracts/`, `SECURITY.md`, and the shared docs.
  - A data-fetch agent is running in another Antigravity conversation right now.
  - Another Claude session owns `model/`, `train/`, and `prep/`, and they call into `runtime/`.
- **Rules:** no installs, no downloads, and no network. Use the project venv `.venv/bin/python` and the system `cc`.
- **Frozen, because the main session's code depends on these:**
  - `runtime.export.export_xlm(weights, path, quant=..., group_size=..., config=...)`: same parameters and defaults. New parameters may be added, but only as optional keyword arguments.
  - `runtime.ref_forward.forward(weights, ids)`: unchanged.
  - The `runtime/xlm` command-line flags (`--ids`, `--steps`, `--temp`, `--top-p`, `--seed`, `--dump-logits`, `--vocab`, `--threads`, `--bench`): they keep their meaning. New flags may be added.
  - Every `.xlm` file written before W2 still loads.
  - **Output format** (added 19:02 at the main session's request): the single stdout line `ids: a,b,c` stays exactly as it is.
    - `model/memorize.py` parses it, and runs with `--temp 0 --threads 8` and no vocab.
    - `model/test_model.py` runs with `--ids ... --steps 0 --threads 1 --dump-logits` and no vocab.
    - Both of those calls must behave and print exactly as they do now. The one exception: the single no-hash warning goes to stderr, never stdout.
- **Acceptance gate:** `.venv/bin/python -m unittest model/test_model.py` must still pass, unmodified. Run it, and paste its output in the report.

## Work items

### A. S1-E: hardening

1. **Header limits, checked before any allocation:** `dim ≤ 8192`, `n_layers ≤ 128`, `n_heads ≤ 256`, `ffn_dim ≤ 65536`, `vocab_size ≤ 262144`, `max_seq ≤ 32768`, `group_size` from 1 to 4096, and `dim % n_heads == 0` with an even head dimension. The `norm_eps` and `rope_base` values must be finite and greater than 0. Also guard against integer overflow in every size calculation.
2. **`--sha256 <64 hex>`:** before loading, hash the whole `.xlm` file and refuse to load it on a mismatch. This flag is optional.
3. **No vocab auto-discovery.** Remove the code that loads `<model>.vocab` automatically. The vocab file is used only when `--vocab` is given.
   - `export_xlm` gains an optional `vocab_sha256=None`, which it writes into header bytes 48–79. These bytes are zero today.
   - When that field isn't all zeros and `--vocab` is given, the vocab file's SHA-256 must match, or the runtime refuses to start.
   - When the field is all zeros, it means no hash was recorded: print one warning and continue.
   - Keep the header version at 1, and add the byte layout to `runtime/FORMAT.md`.

### B. S1-F: fuzzing

4. **Build a mutation fuzzer** (`runtime/fuzz.py`, deterministic seed) that feeds **100,000** corrupted `.xlm` and `.vocab` inputs to the ASan/UBSan build. Mutations include bit flips, truncation, extension, header-field edits (including the new limits), and garbage vocab entries.
   - The pass condition is **0 crashes and 0 sanitizer reports**. Every input must end with exit code 0 or a clean error exit.
   - Record the wall time. If 100,000 cases would take more than 2 hours, report the measured rate and run as many as fit in 2 hours, stating the count clearly.
   - Also fuzz the command-line values: `--steps` and the prompt length are capped at `max_seq`, and non-numeric values are rejected.

### C. Text encoding in C

5. **`--text "<string>"` encodes a prompt in C**, exactly as `tokenizer/bpe.py` `Tokenizer.encode(text, allow_special=False)` does, using the same pre-split pattern, merges, and byte fallback. It reads the merges from the tokenizer JSON or from an extended vocab file; choose one, and log the choice.
   - Python's `re` uses Unicode character classes, so generate the C tables from Python `unicodedata` with a script committed in `runtime/`. Pin the Unicode version and record it.
   - **Parity, with 0 mismatches:** the C and Python ID sequences must be identical for (a) every string in the T1 test fixtures, (b) 2,000 generated strings covering accents, Hindi, CJK, emoji, LaTeX, code, control bytes, and long whitespace runs, and (c) 300 chunks of real text from `tokenizer/` and `eval/` files (read only).
   - Report the encode speed in MB/s.

### D. x86-64 SIMD

6. **Add an AVX2+FMA matrix-vector path for `f32` and `q8`,** behind `#if defined(__AVX2__) && defined(__FMA__)`. It's opt-in through a Makefile target `xlm_x86_avx2`. The portable path stays the default.
   - This Mac can't run x86 code (there's no Rosetta), so the path **must cross-compile cleanly with `-Werror` for `x86_64-apple-macos` and is labeled UNVERIFIED** in the report until it runs on an Intel or AMD machine.
   - Keep the AVX2 code as small as possible, and add a self-test mode (`--selftest`) that compares SIMD and portable results on random matrices. That way, the first run on x86 proves it in one command.

## Tests

- All 6 W1 tests still pass.
- Add W2 tests to `runtime/test_runtime.py`:
  - Header limits: each limit violated by one rejects cleanly, under ASan.
  - `--sha256`: a matching hash loads, and a hash one character off is refused.
  - Vocab hashing: there's no auto-discovery, a mismatched vocab is refused, and a header with no recorded hash warns once.
  - Encoder parity, on a fixed subset of 500 strings so it runs quickly.
  - `--selftest` passes on the native build.
- The fast suite must stay at **75 s or less**. The 100,000-case fuzz run is a separate command whose output is pasted into the report.

## REPORT_W2.md must include

- Test output, pasted verbatim, including `model/test_model.py`.
- The fuzz count, rate, and result.
- Parity counts for each corpus.
- Encode speed in MB/s.
- Decode speed before and after on this Mac (it must not regress by more than 5%).
- The cross-compile log.
- Every deviation from this contract, and why.
