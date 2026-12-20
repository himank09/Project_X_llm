# Tokenizer Decisions (`tokenizer/`)

Log of design and implementation decisions for Contract T1 (`contracts/T1_tokenizer.md`), recorded as each decision is made.

---

## D1 — Pre-splitting regex using stdlib `re`
- **Timestamp:** 2026-12-19 21:50:51 IST
- **Chose:**
  ```python
  r"(?i:'s|'t|'re|'ve|'m|'ll|'d)| ?[^\W\d_]+|\d| ?(?:[^\s\w]|_)+|[\r\n]+|[^\S\r\n]+(?=[ ][^\s\d])|[^\S\r\n]+"
  ```
- **Why:**
  - Uses only Python stdlib `re` (no third-party `regex` dependency).
  - Covers all 1,112,064 valid Unicode scalar values losslessly (verified across `0x0000..0x10FFFF` excluding surrogates), guaranteeing round-trip safety on emoji, CJK, LaTeX, code, tabs, and `\r\n`.
  - Splits every Unicode decimal digit (`\d`) one at a time so arithmetic stays learnable and digits never fuse with spaces, letters, or other digits.
  - Attaches a single leading ASCII space (` ?`) to letter and punctuation runs (standard GPT-2/Llama-style compression win) while keeping horizontal whitespace runs (`\t\t`, indentation spaces) and `\r\n` runs intact without catastrophic backtracking.
  - Separates `_` from letters (`[^\W\d_]`) so snake_case identifiers (`vocab_size`) share subword pieces across underscores while grouping punctuation/operator runs (`==`, `__`).
- **Rejected alternatives:**
  - Third-party `regex` with `\p{L}`/`\p{N}`: violates the stdlib + `numpy` only dependency rule.
  - Grouping spaces with `\s*[\r\n]+|\s+(?!\S)|\s+`: caused `\s+(?!\S)` to split `\t\t` into `['\t', '\t']` and split `"a   \r\nb"` across `\r` and `\n`.
  - Never attaching a leading space to words: wastes ~15–20% extra tokens on spaces between words in English prose and code.

## D2 — Fast exact incremental BPE trainer with lazy max-heap
- **Timestamp:** 2026-12-19 21:50:51 IST
- **Chose:** Pre-split `text_iter` into a deduplicated `Counter[str]` of unique pieces (UTF-8 encoding only unique pieces), then run BPE using a `pair_counts` dict, a `pair_to_words` inverted index, local merge-site pair-count deltas, and a Python `heapq` min-heap keyed by `(-count, (a, b))` with lazy staleness checks. Stop early with a loud `UserWarning` if no pair has `count >= 2`.
- **Why:**
  - Naive full-corpus rescanning per merge is `O(merges × unique_tokens)` and takes tens of minutes in pure Python for 32k merges on 10 MB.
  - Keying the min-heap by `(-count, (a, b))` naturally selects the highest-frequency pair and breaks ties by the lowest `(a, b)` tuple, matching the contract's determinism rule exactly.
  - Stopping when `max_count < 2` avoids memorizing singleton hapax legomena while keeping token IDs contiguous (`0..255` raw bytes, `256..256+M-1` merges, `256+M..vocab_size-1` specials).
- **Rejected alternatives:**
  - Naive rescanning over all unique words on every merge: far too slow for 32k vocab on 10 MB.
  - NumPy-vectorized full-array scans per merge: still linear in total token count per merge (~32k scans), slower than an inverted index touching only affected unique words.
  - Merging pairs with `count == 1`: bloats vocab with one-off corpus strings that provide zero compression.

## D3 — Hybrid BPE encoder (`O(L^2)` fast path for short pieces, `O(L log L)` linked-list + heap for long pieces) with bounded piece cache
- **Timestamp:** 2026-12-19 21:50:51 IST
- **Chose:** Cache encoded IDs for repeated pre-split pieces (bounded dict cleared or evicted at 65,536 entries). On cache miss, use a tight list loop for pieces `<= 64` bytes and a doubly-linked list + min-heap of `(rank, pos)` for pieces `> 64` bytes.
- **Why:**
  - Common pieces (`<= 64` bytes) represent >99% of text and run fastest without linked-list/heap setup overhead, while the piece cache gives high steady-state throughput on real prose and code.
  - Pieces `> 64` bytes (e.g., long punctuation runs, base64, or spaceless CJK) would trigger `O(L^2)` blowup in a naive loop; the `(rank, pos)` heap guarantees `O(L log L)` worst-case time while preserving exact left-to-right merge order on equal ranks.
- **Rejected alternatives:**
  - Pure naive `O(L^2)` encoder: catastrophic worst-case throughput on long spaceless pieces.
  - Pure linked-list + heap for all pieces: extra per-piece allocation overhead hurts throughput on typical 4–8 byte words.
  - Unbounded cache: unbounded memory growth on streaming or adversarial unique inputs.

## D4 — Single-file canonical JSON format and fail-closed validation
- **Timestamp:** 2026-12-19 21:50:51 IST
- **Chose:** Save one UTF-8 JSON file containing `{"merges": [[a, b], ...], "pattern": "...", "special_tokens": [...], "version": 1}` serialized with `json.dumps(..., ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n"`. Validate schema, merge ID bounds, and token ID ranges on `load()` and `decode()`; reject `isinstance(text_iter, str)` in `train()`.
- **Why:**
  - Canonical key order, compact separators, and zero host/time metadata guarantee byte-identical output across identical training runs.
  - Storing merge pairs (not expanded byte strings) keeps a 32k vocab file around ~380 KB and reconstructs exact byte tables deterministically.
  - Rejecting out-of-range/negative token IDs in `decode()` prevents silent Python negative-index wraparound; rejecting a raw `str` in `train()` prevents accidental character-by-character splitting.
- **Rejected alternatives:**
  - Pretty-printed JSON with base64 vocab table: larger, redundant with merges, and more surface for inconsistency.
  - Silently wrapping negative IDs or ignoring corrupt merges: violates fail-closed discipline.

## D5 — Test suite compatible with both `unittest` and `pytest` (no installs)
- **Timestamp:** 2026-12-19 21:50:51 IST
- **Chose:** Write `tokenizer/test_bpe.py` using stdlib `unittest.TestCase` classes with `test_*` methods, and run it via `.venv/bin/python -m unittest -v tokenizer/test_bpe.py`.
- **Why:** `.venv/bin/python` (Python 3.14.11) does not have `pytest` installed, and the contract explicitly prohibits installing new packages and permits falling back to stdlib `unittest` while telling Himank. Using `unittest.TestCase` means the exact same file will also run cleanly under `python -m pytest tokenizer` if `pytest` is installed later.
- **Rejected alternatives:**
  - Installing `pytest` into `.venv`: explicitly forbidden by the contract and autonomy rules.
  - Writing pytest-only fixtures/decorators: would fail to run in the current `.venv`.

## D6 — Benchmark corpus and measurement methodology (`tokenizer/bench_bpe.py`)
- **Timestamp:** 2026-12-19 21:53:34 IST
- **Chose:** Build a reproducible 10.00 MiB (10,485,760 UTF-8 bytes) training corpus from existing on-disk Python 3.14 standard library `.py` files (PSF open-source license, sorted deterministically by relative path), plus two disjoint held-out evaluation sets: (a) the next ~2 MiB of unseen stdlib `.py` files (code + English docstrings) and (b) plain-text documentation files from `/usr/share/doc/postfix/*README*` (English prose), plus adversarial stress inputs (digits-only, uncached random ASCII, long spaceless CJK/emoji) to expose true worst-case throughput and compression.
- **Why:**
  - Uses zero downloads and stays completely self-contained with text already on disk.
  - Mixes English prose (docstrings/comments/docs) with Python code, matching Project X's college coursework/coding domain far better than a bare word list like `/usr/share/dict/words`.
  - Evaluates compression and throughput on strictly held-out files so numbers are not inflated by training-set memorization, and measures both cold-cache and warm-cache throughput as well as per-file and adversarial worst cases.
- **Rejected alternatives:**
  - `/usr/share/dict/words`: word list with no sentences, punctuation, or repetition; unrepresentative for BPE compression and training.
  - Downloading Project Gutenberg / Wikipedia: unnecessary network download when >42 MB of clean open-source text is already on disk.
  - Measuring compression on the training sample: leaks training memorization into reported bytes/token.

## D7 — Decouple encode cache piece-length cap (`_CACHE_MAX_PIECE_LEN = 256`) from heap threshold (`64`)
- **Timestamp:** 2026-12-19 21:54:46 IST
- **Chose:** Cache encoded pieces up to 256 characters (`_CACHE_MAX_PIECE_LEN = 256`) while keeping `_LONG_PIECE_THRESHOLD = 64` for switching from the tight loop to the `O(L log L)` linked-list + heap encoder.
- **Why:** Inspecting the worst-case warm-cache throughput file (`MILTER_README`, 10.23 MB/s vs 28.84 MB/s average) revealed repeated 79-character dashed divider lines (`"-" * 79`) that exceeded 64 chars and missed the cache on every occurrence. Raising the cacheable length cap to 256 covers standard 80–120 column dividers and long URLs/identifiers while still keeping multi-kilobyte blobs out of the cache.
- **Rejected alternatives:**
  - Keeping the cache cap at 64: leaves common 79-character ASCII dividers uncached.
  - Caching arbitrarily long pieces: risks bloating cache memory on adversarial multi-megabyte single-piece strings.

## D8 — Review-driven hardening: loud early-stop warning, strict JSON/regex validation, and unbiased benchmark splits
- **Timestamp:** 2026-12-19 21:59:37 IST
- **Chose:**
  1. Emit a `UserWarning` in `Tokenizer.train()` whenever training stops early (`len(merges) < num_merges`) so callers never get a silently smaller `vocab_size` or shifted special-token IDs.
  2. Tighten `Tokenizer.__init__()` and `Tokenizer.load()` to reject non-`int` versions (`bool`/`float`), capturing-group regexes (`groups != 0`), invalid regex syntax (wrapped as `ValueError`), and non-integer merge IDs.
  3. Fix `tokenizer/bench_bpe.py` to exclude `site-packages/` from the stdlib corpus, shuffle stdlib files with fixed seed `20261219` so train and held-out share the same distribution, warm the encode cache on a disjoint training slice instead of re-encoding held-out files, run all 3 timed training passes with `verbose=False`, and report both unfiltered and `>= 4 KiB` per-file worst-case throughput with explicit small-file counts.
- **Why:** Two-track independent review (Literal + Intent) caught silent early-stop shortfall in `test_bpe.py`, `site-packages/pip` contamination in the held-out split, +45% warm-cache inflation from re-encoding identical files, and schema edge cases (`version: true`, capturing-group patterns).
- **Rejected alternatives:**
  - Raising an exception on early stop: would break legitimate small-corpus tests (such as hand-checked tiny corpora) where callers ask for a larger `vocab_size` than the corpus supports.
  - Padding unreachable merges with dummy tokens: violates BPE invariants and wastes embedding rows.
  - Keeping alphabetical stdlib split or same-file warm-cache timing: biases held-out distribution and inflates steady-state MB/s.
