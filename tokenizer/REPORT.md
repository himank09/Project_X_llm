# Report: Contract T1 — Byte-Level BPE Tokenizer (Chunk C2)

**Date:** 2026-12-19 22:01:05 IST  
**Owner:** Antigravity  
**Scope:** `tokenizer/` only (`__init__.py`, `bpe.py`, `test_bpe.py`, `bench_bpe.py`, `DECISIONS.md`, `REPORT.md`). Zero files outside `tokenizer/` were created or modified.  
**Runtime:** `.venv/bin/python` (Python 3.14.11, `numpy` 2.5.5) on Apple M6 (32 GB unified memory). No packages installed; `tokenizer/bpe.py` and `tokenizer/bench_bpe.py` use Python stdlib only (`test_bpe.py` uses stdlib + allowed `numpy`).

---

## 1. Contract Compliance Summary

- **Exact interface (`tokenizer/bpe.py`):** `Tokenizer.SPECIAL_TOKENS`, `train(text_iter, vocab_size, verbose=False)`, `encode(text, allow_special=False)`, `decode(ids)`, `save(path)`, `load(path)`, `vocab_size` property, and `special_id(token)` match `contracts/T1_tokenizer.md` verbatim.
- **ID layout:** `0..255` raw bytes, `256..256 + M - 1` merges in rank order, `256 + M..vocab_size - 1` special tokens in `SPECIAL_TOKENS` order; `vocab_size` includes specials.
- **Pre-splitting:** stdlib `re` only (`DEFAULT_PATTERN`); exhaustively verified lossless across all 1,112,064 valid Unicode scalar values (`0x0000..0x10FFFF` excluding surrogates), splits Unicode decimal digits (`\d`) one at a time, preserves `\r\n` and horizontal whitespace runs, and runs in linear time on 500k-char adversarial runs.
- **Special tokens:** with `allow_special=False`, special strings are encoded as ordinary text and never emit special IDs; with `allow_special=True`, exact special IDs are emitted and round-trip cleanly.
- **Round trip:** `decode(encode(x)) == x` verified on 225 fixed UTF-8 test strings (emoji, ZWJ sequences, CJK, LaTeX, code, tabs, `\r\n`, NUL/control bytes, >64-byte runs) plus every held-out and adversarial file in the benchmark.
- **Determinism:** canonical sorted JSON (`save()`) with lowest-pair tie-breaking via `(-count, (a, b))` min-heap; verified byte-identical across repeated runs and across separate processes with different `PYTHONHASHSEED` values.
- **Two-track review:** independent Literal and Intent reviews found 0 Critical bugs; all High and Medium findings (loud early-stop `UserWarning`, strict JSON/regex validation in `load()`, pure-stdlib non-`site-packages` benchmark split, disjoint warmup cache, explicit small-file reporting) were fixed and re-verified before generating the numbers below.

---

## 2. Measured Benchmarks on This Mac

Reproduced in one command via `.venv/bin/python -m tokenizer.bench_bpe` (zero downloads, all data already on disk):

- **Training corpus (10.00 MiB / 10.49 MB):** 559 pure Python 3.14 standard library `.py` files (`10,485,760` UTF-8 bytes; strictly excluding `site-packages/`, shuffled deterministically with seed `20261219`).
- **Held-out stdlib eval set:** 115 disjoint pure stdlib `.py` files (`2,105,224` bytes; 37 files `< 4 KiB`).
- **Held-out English prose eval set:** 55 files from `/usr/share/doc/postfix` (`1,068,853` bytes; 8 files `< 4 KiB`).
- **Warm-cache methodology:** cache is cleared, warmed on a **disjoint** slice (`train_docs[:200]`), and then timed on **unseen** held-out files (never re-encoding the same files).
- **Adversarial stress cases (100 KB each, measured cold):** `digits_100KB`, `random_ascii_100KB`, `long_cjk_run_100KB` (113,400 B), `long_emoji_run_100KB` (99,200 B), `long_punct_run_100KB`.

### 2.1 Training Time (10.00 MiB, 3 symmetric silent runs each)

| Vocab size | Merges | Run 1 | Run 2 | Run 3 | Mean | Worst (max) | Saved JSON | Save / Load |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **8k (`8,192`)** | 7,931 | 0.575 s | 0.574 s | 0.580 s | **0.58 s** | **0.58 s** | 80.0 KB | 1.5 ms / 9.5 ms |
| **32k (`32,768`)** | 32,507 | 0.666 s | 0.679 s | 0.672 s | **0.67 s** | **0.68 s** | 348.5 KB | 4.8 ms / 12.2 ms |

### 2.2 Encode Throughput (MB/s) — Average and Worst Case

| Vocab | Eval set | Avg (cold) | Avg (warm, disjoint) | Worst file `>= 4 KiB` (cold) | Worst file `>= 4 KiB` (warm) | Unfiltered worst file (cold, tiny-file overhead) | Worst adversarial 100 KB (cold) |
|---|---|---:|---:|---|---|---|---|
| **8k** | Held-out stdlib (115 files) | **19.25 MB/s** | **23.60 MB/s** | **6.33 MB/s** (`html/parser.py`, 23,058 B) | **13.12 MB/s** (`test/test_hash.py`, 12,404 B) | **0.80 MB/s** (`test/typinganndata/partialexecution/b.py`, 43 B; 37/115 `< 4 KiB`) | **7.75 MB/s** (`random_ascii_100KB`) |
| **8k** | Held-out prose (55 files) | **19.57 MB/s** | **23.94 MB/s** | **9.26 MB/s** (`ADDRESS_CLASS_README`, 9,550 B) | **16.70 MB/s** (`ADDRESS_CLASS_README`, 9,550 B) | **4.80 MB/s** (`AAAREADME`, 2,997 B; 8/55 `< 4 KiB`) | — |
| **32k** | Held-out stdlib (115 files) | **18.86 MB/s** | **23.44 MB/s** | **4.22 MB/s** (`test/test_audit.py`, 11,723 B) | **12.86 MB/s** (`test/test_hash.py`, 12,404 B) | **0.86 MB/s** (`test/typinganndata/partialexecution/b.py`, 43 B; 37/115 `< 4 KiB`) | **2.64 MB/s** (`long_punct_run_100KB`) |
| **32k** | Held-out prose (55 files) | **19.29 MB/s** | **23.62 MB/s** | **8.97 MB/s** (`ADDRESS_CLASS_README`, 9,550 B) | **16.54 MB/s** (`ADDRESS_CLASS_README`, 9,550 B) | **4.43 MB/s** (`AAAREADME`, 2,997 B; 8/55 `< 4 KiB`) | — |

### 2.3 Compression (Bytes per Token) — Average and Worst Case

| Vocab | Eval set | Avg B/tok | Best file B/tok | Worst file B/tok (held-out) | Worst adversarial B/tok |
|---|---|---:|---|---|---|
| **8k** | Held-out stdlib | **3.31 B/tok** | 4.23 (`test/test_raise.py`) | **1.90 B/tok** (`test/support/numbers.py`, 1,539 B → 808 toks) | **1.00 B/tok** (`digits_100KB`, `long_cjk_run_100KB`, `long_emoji_run_100KB`) |
| **8k** | Held-out prose | **2.82 B/tok** | 3.70 (`MILTER_README`) | **2.10 B/tok** (`AAAREADME`, 2,997 B → 1,430 toks) | — |
| **32k** | Held-out stdlib | **3.52 B/tok** | 4.65 (`encodings/johab.py`) | **2.04 B/tok** (`test/support/numbers.py`, 1,539 B → 754 toks) | **1.00 B/tok** (`digits_100KB`, `long_cjk_run_100KB`) |
| **32k** | Held-out prose | **3.18 B/tok** | 4.39 (`MILTER_README`) | **2.31 B/tok** (`PACKAGE_README`, 5,932 B → 2,566 toks) | — |

### 2.4 Mechanism of Worst-Case Samples (Opened & Inspected)

- **Worst held-out stdlib compression (`test/support/numbers.py`, 1.90–2.04 B/tok):** Contains tables of numeric literals (`'0_0_0'`, `'1_0000_0000'`, `'0b1001_0100'`, hex/binary underscore literals). Single-digit splitting (`\d`) intentionally emits 1 token per digit (`1.00 B/tok` on digits) to keep arithmetic learnable.
- **Worst held-out prose compression (`AAAREADME` / `PACKAGE_README`, 2.10–2.31 B/tok) & prose throughput (`ADDRESS_CLASS_README`):** Postfix README files embed `nroff` backspace overstriking (`P\bPo\bos\bst\btf\bfi\bix\bx`) for bold headers, fracturing headings into 1-char + `\x08` tokens. Clean prose without overstriking (`MILTER_README`, 35 KB) reaches **3.70 B/tok** (8k) and **4.39 B/tok** (32k).
- **Worst held-out stdlib throughput (`test/typinganndata/partialexecution/b.py` 0.80 MB/s unfiltered; `test/test_audit.py` 4.22 MB/s cold `>= 4 KiB`; `test/test_hash.py` 12.86 MB/s warm `>= 4 KiB`):** On a 43-byte file, fixed Python call/regex overhead (~50 µs) dominates; `test_audit.py` runs early in the cold loop with uncached identifiers; `test_hash.py` contains long numeric hash constants split 1 digit per token.
- **Worst adversarial throughput (`long_punct_run_100KB`, 2.64 MB/s @ 32k):** A single 100,000-byte punctuation piece with zero whitespace bypasses the short loop and exercises the `O(L log L)` linked-list + min-heap encoder across 62,500 merges (37.9 ms total).
- **Worst adversarial compression (`1.00 B/tok`):** Theoretical floor of byte-level BPE, hit by `digits_100KB` (by design) and `long_cjk_run_100KB` (CJK UTF-8 byte pairs absent from the Python stdlib training sample; still round-trips losslessly).

---

## 3. Test Output (Verbatim)

**Note for Himank:** `pytest` is not installed in `.venv/bin/python` (`.venv/bin/python -m pytest` returns `No module named pytest`). Per Contract T1, nothing was installed into `.venv`; `tokenizer/test_bpe.py` uses stdlib `unittest.TestCase` (so it runs cleanly under both `unittest` now and `pytest` if installed later).

Command: `.venv/bin/python -m unittest -v tokenizer/test_bpe.py`

```text
test_01_round_trip_200_plus_strings (tokenizer.test_bpe.TestTokenizerContract.test_01_round_trip_200_plus_strings) ... ok
test_02_determinism_byte_identical_json (tokenizer.test_bpe.TestTokenizerContract.test_02_determinism_byte_identical_json) ... ok
test_03_save_load_identical_ids (tokenizer.test_bpe.TestTokenizerContract.test_03_save_load_identical_ids) ... ok
test_04_special_tokens_and_id_layout (tokenizer.test_bpe.TestTokenizerContract.test_04_special_tokens_and_id_layout) ... ok
test_05_hand_checked_merges (tokenizer.test_bpe.TestTokenizerContract.test_05_hand_checked_merges) ... ok
test_06_equivalence_and_edge_cases (tokenizer.test_bpe.TestTokenizerContract.test_06_equivalence_and_edge_cases) ... ok

----------------------------------------------------------------------
Ran 6 tests in 0.014s

OK
```

---

## 4. Shortcuts Taken, Trade-offs, and Anything Unfinished

- **Unfinished:** Nothing in Contract T1 is unfinished, except running `python -m pytest tokenizer` directly because `pytest` is not installed in `.venv`.
- **Shortcuts / explicit trade-offs:**
  1. **Early stop at `min_pair_count = 2` (with loud `UserWarning`):** If a tiny training corpus has no remaining adjacent pair with frequency `>= 2` before reaching the requested `vocab_size`, `Tokenizer.train()` stops early, emits a `UserWarning` with requested vs actual `vocab_size` and the special-token offset, and keeps IDs contiguous (`0..actual_vocab_size - 1`). Flagged for Himank/C4/C5: always initialize model embeddings from `tokenizer.vocab_size` (not the requested argument).
  2. **Stdlib `re` combining marks:** Because stdlib `re`'s `\w` excludes Unicode combining marks (`Mn`/`Mc`), NFD accented sequences (`e\u0301`) and Indic vowel signs (`हिन्दी`) split between base characters and combining marks. Round-trip remains 100% lossless; full Unicode grapheme/category grouping would require the third-party `regex` package, which is disallowed by contract.
  3. **Benchmark corpus license note:** Both local on-disk benchmark sources are open-source rather than strictly public domain — Python 3.14 stdlib is under the PSF License and `/usr/share/doc/postfix` is under the IBM/Eclipse Public License. Both were chosen to avoid downloading external data while measuring realistic code + prose text already on disk.
  4. **Piece-cache eviction:** `_encode_cache` uses simple full-clear eviction at 65,536 entries (`_CACHE_MAX_PIECE_LEN = 256`) rather than an LRU structure, keeping steady-state encoding simple and fast in pure Python.
  5. **Non-atomic `save()`:** `Tokenizer.save()` writes directly to `path` rather than writing a sibling temp file and renaming.

---

## 5. Suggested Updates to Off-Limits Shared Docs (for Claude Code)

Per contract, Antigravity did not edit `PROJECT_NOTES.md`, `CHANGELOG.md`, or `FILE_INDEX.md`. Suggested entries:

- **`FILE_INDEX.md`:** Add `tokenizer/` (`__init__.py`, `bpe.py`, `test_bpe.py`, `bench_bpe.py`, `DECISIONS.md`, `REPORT.md`) — byte-level BPE tokenizer, tests, and benchmarks (Chunk C2, Contract T1).
- **`CHANGELOG.md`:** Record completion of Chunk C2 (`tokenizer/`): from-scratch stdlib byte-level BPE tokenizer (~0.58 s for 8k and ~0.67 s for 32k on 10 MiB, ~19–24 MB/s encode throughput, 3.31–3.52 B/tok on held-out stdlib, 6/6 unittest tests passing in 0.014 s).
- **`PROJECT_NOTES.md`:** Mark C2 as built and ready for Claude Code integration/review; note `pytest` is not yet installed in `.venv`.
