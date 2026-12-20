> **SUPERSEDED 2026-12-20 (D13).** Himank kept the main session's C4 (`prep/pretokenize.py`, output `data/shards/`). The Antigravity agent under this contract was stopped at 18:54 IST after 0 of 6 steps. Known gap in this contract: it did not trim sources to the D7 shares or the 2.2B total (D1 step 6).

# Contract K1: C4 corpus tokenizer and token shards

- **Owner:** Antigravity (reassigned from Claude Code on 2026-12-20 at Himank's instruction to keep both tools busy). Rook oversees and verifies.
- **Inputs:**
  - `data/clean/<source>/{train,val}/part-NNNNN.jsonl.gz`, written by C1 Part B (`data/pipeline/`). Each line is `{"id", "source", "text", "meta"}`, sorted by `id`. A source is ready only when `data/clean/<source>/{train,val}/_DONE.json` both exist.
  - `tokenizer/bpe.py` (contract T1). Use it as is; do not edit it.
- **Output format:** `xtok1`, exactly as defined and read by `train/shards.py` (main session's C6). Read that file first. Do not edit `train/`. `open_shards(dir, "train")` and `open_shards(dir, "val")` must both succeed on your output.

## Folders

- **You write only:** `tokshard/` (code, tests, `DECISIONS.md`, `REPORT.md`) and `data/tok/` (tokenizer artifact and outputs).
- **Off limits:** everything else, including `data/clean/`, `data/raw/`, `data/pipeline/`, `train/`, `model/`, `tokenizer/`, and the shared docs.
- **Rules:** no installs, no downloads, no network. Use the project venv `.venv/bin/python` (numpy, pyarrow, and stdlib only).

## Steps

1. **Tokenizer training sample, train split only.**
   - Take documents from `data/clean/*/train/` only. **No validation document may be in the sample** (leakage rule).
   - Selection is deterministic: rank documents by `sha256("toksample:" + id)` and take the lowest-ranked ones per source until that source's byte quota is filled.
   - Quotas follow the source mix: fineweb_edu 45%, cosmopedia_v2 20%, finemath 15%, stack_edu 10%, wikipedia 7%, openstax 3%.
   - Total sample size: as large as trains in **at most 30 minutes** on this Mac. Measure on growing samples first, and record the measured curve in `DECISIONS.md`.
2. **Train** `Tokenizer.train(...)` with `vocab_size=32768` and the default pattern.
   - Save it to `data/tok/tokenizer.json`, plus `data/tok/tokenizer.sha256`.
   - If the resulting `vocab_size` is not 32768, stop and report; don't continue.
3. **Encode every document** in train and val, in parallel (multiprocessing, up to 10 workers).
   - Encode with `allow_special=False`, so text containing `<|...|>` stays plain bytes.
   - Each document becomes its token IDs followed by `eos_id = special_id("<|eos|>")`.
   - **OpenStax train** documents are written twice (2 passes, per the data plan). Every other source is written once. No source may exceed 4 passes.
   - **Order** is deterministic and independent of the worker count: documents are interleaved by `sha256("order:" + id)`, with OpenStax's second copy using `"order2:" + id`.
4. **Write the shards.**
   - Output goes to `data/tok/shards/` with `manifest.json` in xtok1 format, 2^26 tokens per shard. Writing in parallel is fine if the bytes match a serial run exactly.
   - Add `data/tok/STATS.json`. Per source and split: docs, text bytes, tokens, bytes per token, and the share of total train tokens.
   - Also record the tokenizer SHA-256 and the C1 `MANIFEST.json` SHA-256.
5. **Resumable.** Save progress per input part file, so a relaunch skips finished work and the final output is byte-identical. Log progress with units done out of the total, the rate, and an ETA to `data/tok/logs/encode.log`.

## Tests

Put the tests in `tokshard/test_tokshard.py`, using `unittest`. They run on a fixture `data/clean`-format tree you create in a temp dir. Total runtime must be 75 s or less.

1. **Round trip:** decoding each document's token span from the shards gives back the exact cleaned text. The doc count matches, OpenStax train appears exactly twice, and no validation id appears in the train shards or the tokenizer sample.
2. **Determinism:** two full runs, with 1 worker and with 4 workers, produce byte-identical `manifest.json` and `.bin` files.
3. **Fail closed:** `train.shards.open_shards` accepts the output, and rejects a shard with one flipped byte or a manifest with a wrong token count. A source missing its `_DONE.json` makes the run stop with a clear message.

## Before the real data exists

`data/clean/` will not exist until C1 finishes. Build and test everything on fixtures now. Then run a **dry run** on a synthetic 50 MB fixture to measure the encode rate per worker. Write the projected wall time for the real corpus (about 7.6 GB of text) to `REPORT.md`, labeled as an estimate.

Then stop with `tokshard/STATUS` containing `READY_FOR_REAL_DATA`. Rook starts the real run once C1 is verified.

## REPORT.md must include

- The test output, pasted verbatim.
- The tokenizer training curve: sample size against wall time.
- The dry-run encode rate.
- The projected time.
- Every deviation from this contract, and why.
