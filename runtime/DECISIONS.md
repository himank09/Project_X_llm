# Runtime Decisions (`runtime/`)

Log of design and implementation decisions for Contract W1 (`contracts/W1_runtime.md`), recorded as each decision is made.

---

## D1 — Weight dictionary schema and `ref_forward.py` interface
- **Timestamp:** 2026-12-20 12:11:20 IST
- **Chose:** Represent model weights as a flat Python `dict` with keys `"tok_emb"`, `"layers.{i}.attn_norm"`, `"layers.{i}.wqkv"`, `"layers.{i}.wo"`, `"layers.{i}.mlp_norm"`, `"layers.{i}.w1"`, `"layers.{i}.w3"`, `"layers.{i}.w2"`, `"final_norm"`, plus an optional `"config"` dict (`dim`, `n_layers`, `n_heads`, `ffn_dim`, `vocab_size`, `max_seq`, `norm_eps`, `rope_base`). All matrices use `[out, in]` row-major `float32`. `ref_forward.forward(weights, ids)` accepts any 1-D sequence of token IDs, infers config from tensor shapes if `"config"` is omitted (with `head_dim=64`), and returns `float32` logits of shape `[T, V]`.
- **Why:** Matches the contract's exact tensor names and `[out, in]` convention, maps 1-to-1 to `bench/bench_mlx.py` (`GPT` / `Block` parameters), and lets unit tests run both full-size (`dim=768, L=12, V=32768`) and smaller models cleanly without hard-coding `vocab_size` or layer counts.
- **Rejected alternatives:**
  - Nested list-of-dicts per layer: harder to diff or map to MLX/PyTorch flat `state_dict` keys.
  - Hard-coding the `M` architecture constants inside `ref_forward.py`: violates the contract rule that `vocab_size` is never hard-coded and prevents fast small-model unit tests.

## D2 — `.xlm` q8 tensor layout and strict file-size validation
- **Timestamp:** 2026-12-20 12:11:20 IST
- **Chose:** Each tensor begins at the next 64-byte-aligned file offset (zero-padded between tensors). For q8 2-D matrices `[rows, cols]`, write all `float32` scales `[rows, cols // group_size]` in row-major order immediately followed by all `int8` quantized values `[rows, cols]` in row-major order (no internal padding between scales and int8 values). Quantization is symmetric per group along `in`: `scale = max(|w|) / 127.0`, `q = clip(rint(w / scale), -127, 127)` (and `0` when `scale == 0`). Do not append trailing padding after `final_norm`; the C loader requires `file_size == expected_end_offset` computed with overflow-checked `uint64_t` math before any dynamic allocation.
- **Why:** Matches the contract literally ("All the scales for a matrix come first, then all its int8 values... Start each tensor on a 64-byte boundary"). Keeping scales first guarantees 64-byte alignment for the `float32` scales array, while `int8` needs only 1-byte alignment. Computing exact expected byte size before `malloc` ensures crafted or truncated headers fail closed immediately without OOM or out-of-bounds reads.
- **Rejected alternatives:**
  - Interleaving scale + 64 int8 values per block: violates the contract's "all the scales for a matrix come first, then all its int8 values" layout.
  - Padding scales-to-int8 boundary to 64 bytes: deviates from the literal contract layout and complicates third-party exporters.
  - Accepting files larger than `expected_end_offset`: would silently ignore appended garbage or mismatched header dimensions.

## D3 — Binary `.vocab` sidecar format (`XLV1`) and discovery rules
- **Timestamp:** 2026-12-20 12:11:20 IST
- **Chose:** Write the `.vocab` sidecar as a compact little-endian binary table: 16-byte header (`magic = "XLV1"`, `u32 version = 1`, `u32 vocab_size`, `u32 total_bytes`), followed by `u32 offsets[vocab_size + 1]` (monotonic, `offsets[0] == 0`, `offsets[vocab_size] == total_bytes`), followed by `total_bytes` of raw token bytes taken directly from `tokenizer.bpe.Tokenizer._id_to_bytes`. `export.py` defaults the sidecar path to `<stem>.vocab` for `.xlm` files (or `<path>.vocab` otherwise). In `xlm.c`, auto-discover `<stem>.vocab` then `<model_path>.vocab` (overridable via `--vocab path`). If an explicit `--vocab` is missing or any loaded `.vocab` is corrupt or has a mismatched `vocab_size`, fail closed (exit non-zero). If no sidecar exists during auto-discovery, emit a stderr warning and skip text decoding rather than failing logits-only parity runs.
- **Why:** Storing raw bytes (instead of UTF-8-decoded strings with replacement characters) allows multi-byte UTF-8 sequences split across adjacent byte tokens to concatenate cleanly into valid UTF-8 in C. A fixed-header + offset-table binary format loads in O(1) with strict bounds checks and zero JSON parsing in C.
- **Rejected alternatives:**
  - Loading the tokenizer's JSON merge file directly in C: would require a JSON parser in C and reconstruct merges unnecessarily when the contract asks for a `.vocab` byte table sidecar written by `export.py`.
  - Line-delimited text vocab file: cannot losslessly represent raw bytes `\x00`, `\n`, or partial UTF-8 sequences without escaping.

## D4 — CLI semantics, `--dump-logits`, deterministic PRNG, and prefill optimization
- **Timestamp:** 2026-12-20 12:11:20 IST
- **Chose:**
  - CLI: `./xlm model.xlm --ids 1,2,3 --steps N [--temp T --top-p P --seed S] [--dump-logits path] [--vocab path] [--threads K] [--bench]`. `--ids` and `--steps` are required (`--steps 0` is valid for prompt-only logit dumps; negative values are rejected). Defaults: `--temp 0.0` (greedy), `--top-p 1.0`, `--seed 0`.
  - Stdout prints `ids: <comma-separated generated IDs>\n` and `text: <decoded generated bytes>\n`. All warnings and `--bench` diagnostics go to `stderr`.
  - When `--steps N > 0`, prompt tokens `0..P-1` are fed through the model; `logits[P-1]` predicts generated token `g_0`, and `g_0..g_{N-2}` are fed at positions `P..P+N-2` to predict `g_1..g_{N-1}` (total `P + N - 1` forward positions, matching `ref_forward(weights, prompt + gen[:-1])`). When `--steps 0`, all `P` prompt positions are forwarded.
  - Skip the output-head projection (`final_norm` + `tok_emb @ x`) for intermediate prompt positions `0..P-2` unless `--dump-logits` is set (KV cache state is strictly independent of the output head).
  - Use SplitMix64 for sampling (deterministic across macOS/Linux, unlike `rand()`), with deterministic `(prob desc, id asc)` tie-breaking in top-p `qsort` and lowest-ID tie-breaking in greedy argmax (matching `np.argmax`).
- **Why:** Keeps `--dump-logits` aligned 1-to-1 with `ref_forward.py` across both prompt-only and incremental-generation parity tests, avoids wasting 999 output-head matvecs when benchmarking decode latency at context position 1000, and guarantees cross-platform determinism.
- **Rejected alternatives:**
  - Computing the `32768 x 768` output head on every prompt token even when logits are discarded: wastes ~25M MACs per prompt token during prefill without changing any KV state or sampled token.
  - Using libc `srand`/`rand`: implementation-defined across macOS and Linux, breaking cross-platform determinism.

## D5 — Contiguous per-head KV cache layout and fused `w1`/`w3` + SwiGLU dispatch
- **Timestamp:** 2026-12-20 12:13:57 IST
- **Chose:** Store K and V caches in `[n_layers, n_heads, max_seq, head_dim]` layout, precompute RoPE `cos`/`sin` tables in `double` (stored as `float32`) for all `max_seq` positions at model init, and fuse the SwiGLU gate (`w1`, `w3`, `silu(u) * v`) into a single row-parallel thread-pool dispatch.
- **Why:** Contiguous `[max_seq, head_dim]` slices per head eliminate inter-head stride jumps during causal attention at long contexts (`pos = 1000`), precomputed RoPE tables remove trig calls from the decode loop while matching `ref_forward.py` bit-for-bit, and fusing `w1` + `w3` cuts thread synchronization barriers per layer by 20% while keeping the input vector hot in L1 cache.
- **Rejected alternatives:**
  - `[n_layers, max_seq, dim]` KV cache layout: forces `dim`-float (3 KB) strides between consecutive cached timesteps for each head during attention.
  - Separate `w1`, `w3`, and SwiGLU dispatches: adds 12 unnecessary barrier round-trips per token and extra memory traffic.

## D6 — Portable C11 matvec kernels (`f32` and `q8`) without platform intrinsics
- **Timestamp:** 2026-12-20 12:13:57 IST
- **Chose:** Write portable C11 matvec kernels with `restrict` pointers, 4-accumulator inner unrolling, 2-row tiling for `f32`, and a specialized `group_size == 64` inner loop (plus general fallback) for `q8` using `float32` activations (`scale * sum((float)w[k] * x[k])`). Defer any guarded SIMD intrinsics unless benchmarks show portable auto-vectorized C11 fails to approach memory-bandwidth limits.
- **Why:** Keeps activations in `float32` (maximizing q8-vs-f32 logit cosine similarity and top-1 agreement), preserves exact row-order summation regardless of thread count (guaranteeing bit-for-bit determinism across `--threads`), and compiles cleanly on ARM64, x86-64, macOS, and Linux with `-std=c11 -Wall -Wextra -Werror`.
- **Rejected alternatives:**
  - Dynamic int8 activation quantization (`q8 x q8`): introduces extra activation quantization error that hurts logit accuracy without being required by the contract format.
  - Hard-coding ARM NEON / AVX2 intrinsics from the start: adds dual-path maintenance burden before verifying whether Clang `-O3` auto-vectorization already saturates bandwidth.

## D7 — Persistent hybrid spin+condvar pthread pool with `-DXLM_NO_THREADS` single-threaded build
- **Timestamp:** 2026-12-20 12:13:57 IST
- **Chose:** Implement a persistent thread pool (`n_threads - 1` pthreads plus the main thread as worker 0) using C11 `<stdatomic.h>` generation counters with a short spin budget before falling back to a Dekker-synchronized `pthread_cond_wait` sleep. Guard all threading code behind `#ifndef XLM_NO_THREADS`, and provide `make xlm` (threaded) and `make xlm_st` (single-threaded, libc+libm only) in `runtime/Makefile`. Default `--threads` to `min(ncpu, 8)` in threaded builds (overridable via `--threads K`) and `1` in single-threaded builds.
- **Why:** Reusing worker threads across the ~61 dispatches per token avoids per-matmul thread creation overhead, short spinning eliminates condvar wakeup jitter during tight decode loops while condvar fallback prevents CPU burn when idle, and Dekker `memory_order_seq_cst` synchronization prevents lost wakeups cleanly under ASan/UBSan.
- **Rejected alternatives:**
  - Spawning/joining pthreads per matvec: ~10–30 µs per spawn × 61 dispatches would destroy decode throughput.
  - Pure busy-spin workers without condvar fallback: wastes CPU and risks livelock when oversubscribed or under sanitizers.

## D8 — UTF-8 replacement decoding on `.vocab` output
- **Timestamp:** 2026-12-20 12:13:57 IST
- **Chose:** Concatenate raw token bytes from the `.vocab` table for generated IDs and stream through a small UTF-8 validator that preserves valid multi-byte sequences (including sequences split across adjacent tokens) and replaces invalid bytes/subparts with `U+FFFD` (`\xEF\xBF\xBD`), matching Python's `bytes.decode("utf-8", errors="replace")`.
- **Why:** Random weights frequently generate arbitrary raw byte tokens (`0x80..0xFF`) that do not form valid UTF-8; emitting `U+FFFD` ensures stdout is always valid UTF-8 and matches `tokenizer/bpe.py`'s `decode()` behavior.
- **Rejected alternatives:**
  - Writing raw unvalidated bytes straight to stdout: breaks UTF-8 terminals and `subprocess.run(..., text=True)` on random token sequences.

## D9 — Guarded AArch64 NEON fast path for `f32`/`q8` matvec with portable C11 fallback (`XLM_NO_SIMD`, supersedes D6's SIMD deferral)
- **Timestamp:** 2026-12-20 12:18:45 IST
- **Chose:** Add `#if !defined(XLM_NO_SIMD) && defined(__aarch64__) && defined(__ARM_NEON)` NEON vector kernels (`vld1q_s8` -> `vmovl` -> `vcvtq_f32_s32` -> `vfmaq_f32`, 16 weights/iter, plus 2-row tiling sharing `x` loads) for `f32` and `q8` matvecs, while keeping the full portable C11 implementation as the `#else` fallback (and building/testing `-DXLM_NO_SIMD` to verify both paths).
- **Why:** Measuring the full-size random model (110.1 M params) on Apple M6 showed portable C11 without `-ffast-math` could not auto-vectorize `dot_q8_row` due to strict IEEE-754 floating-point associativity, leaving `q8` at 53.3 tok/s (1T) and 143.2 tok/s (8T) — *slower* than `f32` (97.9 tok/s 1T, 207.3 tok/s 8T) despite `q8` being 3.76× smaller (117 MB vs 440 MB). Explicit NEON widening + FMA keeps fp32 activations (zero extra quantization loss) while allowing `q8` to approach memory-bandwidth limits, and satisfies the contract rule ("no platform-specific intrinsics unless they have a portable fallback").
- **Rejected alternatives:**
  - Passing `-ffast-math` to force auto-vectorization: breaks strict IEEE-754 `isfinite()` / `-INFINITY` checks needed for NaN/Inf header validation and causal attention masking.
  - Leaving `q8` slower than `f32`: defeats the purpose of int8 quantization on CPU.

## D10 — Two-track review hardening (NaN-safe `qsort`, AArch64 guard, bounded layout walk, double-precision sampling, expanded test coverage)
- **Timestamp:** 2026-12-20 12:26:38 IST
- **Chose:**
  1. Make `cmp_prob_desc` and `sample_token`/`sample_argmax` strictly NaN-safe (sorting NaNs last with deterministic ID tie-breaking) and keep sampling probabilities in `double` with `u * norm_sum` rescaling in both `top_p == 1.0` and `top_p < 1.0` paths.
  2. Restrict `XLM_USE_NEON` to `defined(__aarch64__) && defined(__ARM_NEON)` and `cpu_relax` ARM `yield` to `defined(__aarch64__)` so 32-bit ARM falls back cleanly to portable C11.
  3. Bail early in Pass 1 of `walk_model_layout` when `off > file_size` so a crafted header with `n_layers = 0xFFFFFFFF` fails in microseconds instead of spinning 4.29B iterations.
  4. Use `strtof` with `ERANGE` check in `parse_f32_strict` so `--temp 1e100` overflows and `--temp 1e-46` underflows are rejected cleanly; check `ferror(stdout)` after output; report `mmap_ms`, `init_ms`, and `first_tok_ms` separately in `--bench`.
  5. Reconcile `export.py` CLI `--tokenizer` vocab size with `make_random()`, infer config from plain weight dicts in `export_xlm()`, and check finiteness after float32 conversion.
  6. Expand `test_runtime.py` to decode stdout without universal-newline `\r` mangling, test MT attention (`pos >= 32`) across parity/KV-cache/ASan, test q8 KV-cache, test `top_p == 1.0`, test a real trained `tokenizer/bpe.py` vocab (including multi-byte UTF-8 and `U+FFFD` replacement), test missing `.vocab` / `--steps 0` / `--steps 1`, and test NaN weights + huge `n_layers` + multiple corrupt `.vocab` cases under ASan/UBSan.
- **Why:** Independent Literal and Intent reviews identified all of these concrete edge cases (0 Critical, 3 High, 7 Medium across both tracks). Fixing them closes every UB, portability, DoS, and CLI mismatch path before benchmarking.
- **Rejected alternatives:**
  - Ignoring NaN weight payloads in `xlm.c`: leaves a `qsort` strict-weak-ordering UB reachable via a crafted `.xlm` file.
  - Leaving `--bench` with a single `load_ms` number: hides lazy `mmap` page-fault cost and mixes init vs. first-token latency in `REPORT.md`.


---

# Contract W2 Decisions (`contracts/W2_runtime_hardening.md`)

## W2-D1 — Pre-allocation header limits, in-tree C11 SHA-256 (`--sha256`), and explicit-only `.vocab` with `vocab_sha256` (bytes 48–79)
- **Timestamp:** 2026-12-20 19:05:49 IST
- **Chose:**
  1. Open the `.xlm` file descriptor once, verify `fstat` (`S_ISREG`, `st_size >= 256`), and when `--sha256 <64 hex>` is supplied, stream-hash the entire open `fd` in 64 KiB stack chunks using an in-tree FIPS 180-4 C11 SHA-256 implementation before parsing or mapping anything; fail closed on digest mismatch or malformed hex input.
  2. Read the 256-byte `.xlm` header into a stack buffer and enforce all S1-E limits (`1 <= dim <= 8192`, `1 <= n_layers <= 128`, `1 <= n_heads <= 256`, `1 <= ffn_dim <= 65536`, `1 <= vocab_size <= 262144`, `1 <= max_seq <= 32768`, `group_size == 0` for `f32` or `1 <= group_size <= 4096` dividing `dim` and `ffn_dim` for `q8`, `dim % n_heads == 0` with even `head_dim >= 2`, finite `norm_eps > 0` and `rope_base > 0`, reserved bytes `80..255 == 0`) plus overflow-checked exact `expected_size == file_size` **before** calling `mmap()` or any heap `calloc()`. Enforce matching bounds in `runtime/export.py`.
  3. Delete `.vocab` auto-discovery completely: `.vocab` is loaded only when `--vocab <path>` is explicitly passed. Extend `export_xlm(..., vocab_sha256=None)` to accept an optional 64-char hex string or 32-byte digest and write the 32 raw bytes into `.xlm` header offsets `48..79` (`0x00 * 32` when `None`), keeping header `version = 1`. When `--vocab` is passed, read the `.vocab` file once into memory, hash the loaded bytes, fail closed if header bytes `48..79` are non-zero and do not match, and print exactly one warning (`warning: model header has no recorded vocab_sha256; loading unverified vocab ...`) if header bytes `48..79` are all zeros. Document `.xlm` and `.vocab` byte layouts in `runtime/FORMAT.md`.
- **Why:** Checking header bounds and exact expected file size from a stack buffer before `mmap()` or `calloc()` ensures no hostile file can reserve huge virtual mappings or heap allocations. Hashing on the already-open file descriptor / single-read buffer eliminates TOCTOU races between checksum verification and parsing. Using all-zero bytes `48..79` as the "unrecorded" sentinel preserves 100% backward compatibility with all W1 and `model/` `.xlm` files at header `version = 1`.
- **Rejected alternatives:**
  - Invoking external `shasum` or linking OpenSSL / CommonCrypto: breaks the libc+libm-only portability rule and `SECURITY.md`'s no-`exec` invariant.
  - Checking limits after `mmap()` / `LayerWeights` allocation: violates the S1-E "checked before any allocation" requirement.
  - Rejecting all-zero `vocab_sha256` headers when `--vocab` is given: violates the contract's warn-once-and-continue rule and breaks pre-W2 `.xlm` artifacts.

## W2-D2 — Extended `.vocab` v2 binary format (`XLV1`, `version=2`) storing BPE merges for C `--text` encoding
- **Timestamp:** 2026-12-20 19:05:49 IST
- **Chose:** Store BPE merges in an extended `.vocab` format (`magic = "XLV1"`, `u32 version = 2`, `u32 vocab_size`, `u32 total_bytes`, `u32 n_merges` [20-byte header], followed by `u32 offsets[vocab_size + 1]`, `u8 pool[total_bytes]`, and `u32 merges[n_merges][2]` little-endian `(left_id, right_id)` pairs in rank order `0 .. n_merges - 1` producing token ID `256 + idx`). `export_vocab()` writes `version = 2` by default (verifying `tok._pattern_str == DEFAULT_PATTERN`) and supports `version = 1` via an optional keyword argument for legacy tests. `xlm.c` accepts both `version == 1` (for `--ids` decoding backward compatibility) and `version == 2` (required for `--text`), validating at load time that `total_bytes <= 64 MiB`, exact file size matches, tokens `0..255` map to single bytes `0x00..0xFF` (when `vocab_size >= 256`), and every merge `i` satisfies `a < 256 + i`, `b < 256 + i`, has no duplicate `(a, b)`, and `bytes(256 + i) == bytes(a) || bytes(b)`.
- **Why:** Storing merges in `.vocab` lets `--vocab <path>` serve both prompt encoding and output decoding from one compact binary artifact authenticated by `.xlm`'s `vocab_sha256` field, avoids writing an untrusted JSON parser in C (reducing S1-F fuzz attack surface), validates merge DAG acyclicity and byte consistency in O(N) at load time, and keeps W1 `version == 1` `.vocab` files working seamlessly.
- **Rejected alternatives:**
  - Parsing `tokenizer.json` directly in C: requires a custom C JSON parser exposed to hostile inputs, introduces a second sidecar path unauthenticated by `vocab_sha256`, and reconstructs byte tables on every startup.
  - Dropping `version == 1` support in `xlm.c`: breaks pre-W2 `.vocab` files used for `--ids` text decoding.

## W2-D3 — Pinned Unicode 16.0.0 2-stage O(1) class table, exact `DEFAULT_PATTERN` C pre-splitter, and hybrid BPE piece encoder
- **Timestamp:** 2026-12-20 19:08:46 IST
- **Chose:**
  1. Commit `runtime/gen_unicode_tables.py`, pinned to `unicodedata.unidata_version == "16.0.0"`, which derives the 5 mutually exclusive `DEFAULT_PATTERN` character classes (`LETTER`, `DIGIT`, `NEWLINE`, `HSPACE`, `PUNCT`) across all 1,114,112 codepoints from `unicodedata`, verifies 0 differences against Python `re` across all 1,112,064 non-surrogate scalar values (including `(?i:'s)` matching `U+017F` `ſ`, Latin Small Letter Long S), and emits a 21,376-byte nibble-packed 2-stage lookup table (`stage1[cp >> 8]` -> `stage2[blk][(cp & 0xFF) >> 1]`) in `runtime/unicode_tables.h`.
  2. Implement `DEFAULT_PATTERN` pre-splitting directly in C over validated UTF-8 codepoints (rejecting invalid UTF-8 fail-closed), faithfully reproducing branch priority and horizontal-whitespace lookahead `[^\S\r\n]+(?=[ ][^\s\d])` without regex backtracking overhead.
  3. Encode each UTF-8 piece via an open-addressed `(left_id << 32) | right_id -> merged_id` hash table: stack-allocated tight loop for pieces `<= 64` bytes, exact `O(L log L)` lexicographic `(rank, pos)` binary min-heap + doubly-linked list for pieces `> 64` bytes, and a 4,096-entry direct-mapped piece cache (`<= 64` bytes/piece, `<= 64` IDs/piece) to accelerate repeated words.
  4. Support `--text "<string>"` for end-to-end prompt encoding + generation, plus `--text-file <path>`, `--encode-only`, and `--encode-batch <path>` (length-prefixed raw UTF-8 items) so NUL-containing (`\x00`) strings, empty strings (`""`), multi-megabyte MB/s benchmarks, and multi-thousand-string parity corpora run directly through the C encoder without POSIX `execve` NUL truncation or `max_seq` forward-pass limits.
- **Why:** Exhaustive checking against Python 3.14 `re` revealed two subtle Unicode behaviors that naive ASCII/category ports miss: `(?i:'s)` matches `'\u017f'` (`'ſ'`), and Python `\w` includes `Nl`/`No` numerals alongside `L*` letters and `Nd` digits. A 21 KiB 2-stage table fits in L1 cache with O(1) branchless lookup, while the `O(L log L)` heap prevents quadratic blowup on long whitespace or character runs.
- **Rejected alternatives:**
  - Linking PCRE2 or POSIX `<regex.h>`: breaks the libc+libm-only rule (PCRE2) or lacks Python's Unicode 16.0.0 character properties and lookahead (`<regex.h>`).
  - Sorted binary-search range tables for Unicode classes: `O(log R)` branches per codepoint instead of 2 L1 array reads.
  - Only supporting `--text "<argv>"` on the CLI: POSIX `execve` NUL-terminated `argv` cannot carry T1 test fixtures containing embedded `\x00` bytes.

## W2-D4 — Modular C11 header split, opt-in x86-64 AVX2+FMA `f32`/`q8` matvec (`xlm_x86_avx2`), and `--selftest`
- **Timestamp:** 2026-12-20 19:08:46 IST
- **Chose:**
  1. Split `runtime/xlm.c` into clean single-translation-unit headers inside `runtime/` (`sha256.h`, `unicode_tables.h`, `bpe_encode.h`, `simd_kernels.h`) included via relative `#include "..."`, keeping each file focused and readable (~150–1,100 lines) while preserving single-file `cc ... xlm.c -lm` builds.
  2. Guard x86-64 SIMD kernels behind `#if !defined(XLM_NO_SIMD) && defined(__AVX2__) && defined(__FMA__)` using `<immintrin.h>`: `_mm256_loadu_ps` + `_mm256_fmadd_ps` (with 2-row `x`-sharing tiling) for `f32`, and `_mm_loadu_si128` / `_mm_loadl_epi64` -> `_mm256_cvtepi8_epi32` -> `_mm256_cvtepi32_ps` -> `_mm256_fmadd_ps` (strictly reading 16 or 8 bytes within bounds, with 2-row tiling when `group_size % 16 == 0`) for `q8`.
  3. Add opt-in Makefile target `xlm_x86_avx2` (using `-target x86_64-apple-macos -mavx2 -mfma` when cross-compiling on `Darwin-arm64`, and `-mavx2 -mfma` on native `x86_64`, with `-Wall -Wextra -Werror`). Keep portable C11 as the default on x86-64 when `-mavx2 -mfma` is not enabled.
  4. Always compile `matvec_range_portable` alongside the active `matvec_range` backend and expose `./xlm --selftest`, which compares active SIMD vs. portable `f32` and `q8` matvecs across aligned and odd/prime matrix shapes and group sizes (`1`, `15`, `16`, `24`, `32`, `37`, `64`) using deterministic `SplitMix64` inputs (threshold `1e-4`).
- **Why:** `_mm_loadl_epi64` + `_mm256_cvtepi8_epi32` widens 8 signed `int8` weights to `int32` -> `float32` without ever reading past row/group bounds under ASan, keeps activations in `float32` (matching NEON and portable accuracy), cross-compiles cleanly with `-Werror` on Apple Silicon (labeled **UNVERIFIED** at runtime until run on x86-64 hardware), and allows one-command hardware verification via `./xlm_x86_avx2 --selftest`.
- **Rejected alternatives:**
  - `_mm_loadu_si128` for 8-byte `q8` tails: reads 8 bytes past the group/row end, risking an OOB page fault at the end of an `mmap` region or an ASan crash.
  - Int8 activation quantization (`_mm256_maddubs_epi16`): alters numerical semantics relative to the `f32`-activation portable/NEON kernels.

## W2-D5 — Deterministic, idempotent 100,000-case ASan/UBSan mutation fuzzer (`runtime/fuzz.py`)
- **Timestamp:** 2026-12-20 19:20:16 IST
- **Chose:**
  1. Build `runtime/fuzz.py` with an independent per-case deterministic PRNG (`random.Random(seed * 1_000_003 + case_id)`), `--replay <case_id>` single-case reproduction, process-pool batch parallelism (`--workers 8`), and idempotent JSONL batch checkpointing (`--checkpoint <path>`) so relaunches skip already-completed batches and survive interruption.
  2. Distribute the 100,000 cases across 6 mutation families targeting `runtime/xlm_asan`:
     - `.xlm` bit/byte flips across headers, alignment padding, `f32` weights, and `q8` scales/values (exercising full forward passes, sampling, and UTF-8 replacement decoding on NaN/Inf/subnormal weights under ASan/UBSan);
     - `.xlm` truncations (`0..size-1`) and extensions (`size+1..size+4096`);
     - `.xlm` header-field edits covering every S1-E limit (`dim`, `n_layers`, `n_heads`, `ffn_dim`, `vocab_size`, `max_seq`, `group_size`, odd/indivisible `head_dim`, `norm_eps`, `rope_base`, reserved bytes `80..255`, tampered `vocab_sha256`, and `uint64` overflow combinations);
     - `.vocab` v1 and v2 mutations (bad magic/version, truncated headers, `total_bytes > 64 MiB`, non-monotonic/OOB offsets, corrupted `0..255` raw-byte entries, cyclic/forward/duplicate/byte-mismatched BPE merges, and arbitrary invalid UTF-8 byte pools), testing **both** mismatched-hash rejection and hash-updated deep parser reachability;
     - `--text`, `--text-file`, and `--encode-batch` mutations (invalid UTF-8, overlong sequences, UTF-16 surrogates, `> U+10FFFF` bytes, embedded `\x00` bytes, empty prompts, prompts exceeding `max_seq`, and corrupted batch length prefixes);
     - CLI flag fuzzing (`--steps > max_seq`, prompt `--ids` length `> max_seq`, out-of-range token IDs, `--threads` outside `[1, 256]`, `--sha256` off-by-1 / malformed hex, and non-numeric / negative / NaN / Inf / overflow strings for `--steps`, `--temp`, `--top-p`, `--seed`, `--threads`, `--ids`).
  3. Enforce `crashes == 0`, `sanitizer_reports == 0`, `timeouts == 0`, and `validation_bypasses == 0` (any `must_reject` case returning exit code `0` fails the run).
- **Why:** Recomputing `vocab_sha256` (or testing unrecorded-hash headers) on 75% of the `.vocab` mutations ensures the fuzzer reaches deep into the `.vocab` offset/merge loader, BPE encoder, and UTF-8 replacement decoder rather than stopping at the SHA-256 gate every time, while per-case deterministic seeding guarantees any failure is reproducible regardless of worker scheduling.
- **Rejected alternatives:**
  - Sequential single-process execution without checkpointing: ~8× slower on a 12-core Apple M6 and loses progress if interrupted.
  - Only mutating `.vocab` against a fixed `vocab_sha256` header: 99.9% of `.vocab` mutations would stop at the SHA-256 check without exercising the `.vocab` parser or BPE merge table validator.

## W2-D6 — Two-track Literal & Intent review hardening (100k file + 20k CLI fuzz split, mapped `--sha256` TOCTOU recheck, cold-cache MB/s, strict sanitizer assertions)
- **Timestamp:** 2026-12-20 19:42:12 IST
- **Chose:**
  1. Split `runtime/fuzz.py`'s default schedule into **100,000 corrupted `.xlm` and `.vocab` file cases** (`--file-cases 100000`) plus **20,000 CLI / `--text` / `--encode-batch` cases** (`--cli-cases 20000`, **120,000** total ASan/UBSan cases) so the 100k corrupted-file requirement in `SECURITY.md` S1-F is satisfied literally without subsampling. Fix `q8` rotation in `xlm_bitflip` and tighten `must_reject` so random mutations that produce genuinely valid `.xlm` headers, UTF-8 strings, or v1 `.vocab` offsets are not misclassified as bypasses.
  2. Re-verify `sha256_bytes((const uint8_t *)mapped, file_size, ...)` over the `mmap`'d region in `model_load()` when `--sha256` is passed (closing any residual payload TOCTOU window between `pread` and `mmap`), guard the FIPS 180-4 $2^{64}$-bit message limit and `off_t` bounds in `sha256.h`, and retry `EINTR` on trailing 1-byte EOF probes in `sha256.h` and `bpe_encode.h`.
  3. Make `vocab_sha256` keyword-only (`*, vocab_sha256=None`) in `export_xlm()`, enforce the 64 MiB `MAX_VOCAB_POOL_BYTES` cap in `export_vocab()`, and clean up temp files on `BaseException`.
  4. Report **unrepeated cold-cache** C encode throughput (zero synthetic blob repetition, fresh process per run) alongside warm-cache throughput in `runtime/verify_encoder.py`.
  5. Enable `abort_on_error=1` in `test_runtime.py` ASan/UBSan options, assert all sanitizer markers across `test_06..test_11`, and accept both `"x86_64"` (macOS) and `"x86-64"` (Linux) `file(1)` outputs in `test_11`.
- **Why:** Independent read-only Literal and Intent reviews identified all of these concrete improvements (0 C-runtime memory-safety bugs; fuzzer `must_reject` false positives and 75k/25k file-vs-CLI split, `pread`-to-`mmap` payload TOCTOU under `--sha256`, repeated-blob cache inflation in MB/s measurement, and stricter test assertions).
- **Rejected alternatives:**
  - Leaving `--cases 100000` mixed 75% file / 25% CLI: silently subsamples corrupted `.xlm`/`.vocab` file cases below the 100,000 target in `SECURITY.md` S1-F.
  - Reporting only 25×-repeated 5 MB buffer MB/s: overstates cold-cache `--text` piece-cache hit rate.


---

# Contract W3 Decisions (`contracts/W3_runtime_int4.md`)

## W3-D1 — Preserving frozen `export_xlm` signature while adding `weight_type="q4"` and `load_xlm_as_f32`
- **Timestamp:** 2026-12-20 21:13:46 IST
- **Chose:** Keep `export_xlm(weights, path, quant="f32", group_size=64, config=None, *, vocab_sha256=None, weight_type=None)` with its exact existing positional and keyword arguments unchanged, adding `weight_type` as a keyword-only alias that accepts `"f32"`, `"q8"`, or `"q4"` (and accepting `"q4"` via `quant` as well; conflicting non-default `quant` and `weight_type` raises `ValueError`). Implement `quantize_q4()`, `dequantize_q4()`, and `load_xlm_as_f32()` directly in `runtime/export.py` so the Python reference parses and dequantizes the actual on-disk `.xlm` q4 file before calling `runtime/ref_forward.py`. For zero groups (or subnormal groups whose `max_abs / 7.0` underflows to `0.0` in `float32`), write `scale = 0.0` and `q = 0` biased to code `8` (`0x88` packed byte) so code `0` (`-8`) never appears.
- **Why:** Satisfies both Frozen #2 (`export_xlm` positional/keyword arguments and `f32`/`q8` outputs remain byte-identical) and Required Work #1 (`export_xlm(..., weight_type="q4", group_size=G)`), while keeping `runtime/ref_forward.py` pure and unmodified.
- **Rejected alternatives:**
  - Renaming `quant` to `weight_type`: would break existing callers (`model/test_model.py`, `model/memorize.py`, `runtime/test_runtime.py`) and violate Frozen #2.
  - Packing zero groups as `0x00` bytes: violates the contract rule that code `0` (`-8`) never appears and would be rejected at load.

## W3-D2 — Upfront load-time SWAR validation of `q4` code `0` (`-8`) nibbles
- **Timestamp:** 2026-12-20 21:13:46 IST
- **Chose:** Validate all `q4` header bounds (`group_size` even, in `2..4096`, dividing `dim` and `ffn_dim`, plus exact overflow-checked file size) on the stack before `mmap()` or any `calloc()`. Immediately after `mmap()` and `walk_model_layout()` inside `model_load()`, scan all packed `q4` matrix payloads (`tok_emb`, `wqkv`, `wo`, `w1`, `w3`, `w2`) using an alignment-safe (`memcpy`) 64-bit SWAR zero-nibble check (`(((lo - 0x01...) | (hi - 0x01...)) & 0x80...) != 0`) plus scalar tail for the final `< 8` bytes, rejecting the file before `runstate_init()` or any forward pass if any nibble equals `0`.
- **Why:** Guarantees fail-closed rejection at load even if a forbidden code `0` hides in an unreferenced embedding row or when `--steps 0`, keeps zero validation overhead out of the hot matvec inner loops, and has zero unaligned-pointer UB under UBSan.
- **Rejected alternatives:**
  - Checking for code `0` inside `dot_q4_row` / `embed_lookup`: would miss forbidden nibbles in unaccessed tokens/rows and add branch overhead to every matvec inner loop.
  - Skipping code `0` validation: directly violates Contract W3 ("Code `0` (value -8) never appears; a loader that sees it rejects the file").

## W3-D3 — `q4` matvec kernels: portable C11, AArch64 NEON (`vld2q_f32` deinterleaving), and opt-in x86-64 AVX2+FMA
- **Timestamp:** 2026-12-20 21:13:46 IST
- **Chose:**
  1. Portable C11 (`dot_q4_row_portable` + `matvec_range_portable`): always compiled, unrolled 2 packed bytes (4 columns) per iteration with scalar tail, preserving `float32` activations and exact row-order summation across threads.
  2. AArch64 NEON (`#if XLM_USE_NEON`): load 8 packed bytes (`vld1_u8`), unpack even/odd nibbles via `vand_u8(..., 0x0F)` / `vshr_n_u8(..., 4)` minus `8`, widen `s8 -> s16 -> s32 -> f32`, and FMA directly against hardware-deinterleaved even/odd activations loaded via `vld2q_f32` (with 2-row `x`-sharing tiling when `group_size % 16 == 0`), avoiding all nibble-interleave shuffles.
  3. Opt-in x86-64 AVX2+FMA (`#elif XLM_USE_AVX2`, built only in `xlm_x86_avx2`): load 8 packed bytes (`_mm_loadl_epi64`), extract low/high nibbles, interleave into 16 consecutive `int8` values via `_mm_unpacklo_epi8`, subtract `8`, widen via `_mm256_cvtepi8_epi32 -> _mm256_cvtepi32_ps`, and FMA with `_mm256_fmadd_ps` (plus an alignment-safe 4-byte `_mm_cvtsi32_si128` 8-column tail, scalar `< 8` tail, and 2-row tiling when `group_size % 16 == 0`). Marked **UNVERIFIED** at runtime until `./xlm_x86_avx2 --selftest` runs on x86-64 hardware.
  4. Extend `--selftest` to compare active SIMD vs. portable `q4` across 8 even-`group_size` shapes (`group_size` in `{2, 6, 10, 16, 24, 32, 64}`), leaving `f32` and `q8` hot paths completely untouched.
- **Why:** NEON `vld2q_f32` matches the low-nibble=even / high-nibble=odd contract layout with zero permute instructions, AVX2 `_mm_unpacklo_epi8` never reads past group/row bounds under ASan, and keeping `f32` and `q8` loops untouched prevents any regression or numerical drift on frozen paths.
- **Rejected alternatives:**
  - Packing `q4` weights without a NEON fast path on Apple Silicon: portable C11 without `-ffast-math` cannot auto-vectorize FP reductions and would make `q4` slower than `q8` on Apple CPUs.
  - Dynamic int8 activation quantization for `q4`: adds activation quantization error that would violate the `<= 1e-4` parity gate against `dequantize_q4` + `ref_forward.py`.

## W3-D4 — Mirrored interleaved benchmarking and dedicated `q4` ASan/UBSan fuzzer schedule
- **Timestamp:** 2026-12-20 21:21:21 IST
- **Chose:**
  1. Extend `runtime/bench_runtime.py` with `--baseline <path>` and `--w3-verify`: for each `(threads, ctx_pos)` cell across `{1T, 8T} × {1, 256, 1000}`, run mirrored interleaved rounds (`[preW3_f32, new_f32, preW3_q8, new_q8, new_q4_gs64]` on even rounds, reversed on odd rounds, 20 cached decode steps per run) so `f32`/`q8` regression against `runtime/xlm_preW3` and `q4` speedup are measured under identical thermal and OS cache conditions, reporting both mean and worst-step `tok/s`.
  2. Extend `runtime/fuzz.py` with `--q4-cases <N>` targeting two `q4` seed models (`group_size=32` exercising the 2-row tiled NEON fast path, and `group_size=8` unhashed exercising the scalar tail and warn-once path) across 5 mutation families: `q4_code0_injection` (low/high/both zero nibbles at first/middle/last packed byte), `q4_header` (odd/zero/indivisible/`>4096` `group_size` + all S1-E limits), `q4_trunc_ext`, `q4_nan_scales` + `q4_bitflip` (injecting NaN/Inf/subnormal scales while keeping valid nibbles to exercise full multi-threaded forward + sampling under ASan/UBSan), and `q4_vocab_text_cli` (W2 protections on `q4`). Also update the existing `f32`/`q8` `weight_type` mutation list from `[2, 3, 255, 0xFFFFFFFF]` to `[3, 4, 255, 0xFFFFFFFF]` now that `weight_type == 2` is valid `q4`.
- **Why:** Mirrored interleaving removes systematic drift when checking the `<= 5%` regression budget on `f32`/`q8`, and targeting both `group_size=32` and `group_size=8` plus exact packed byte spans ensures ASan/UBSan exercises every `q4` loader, SWAR validator, SIMD fast path, scalar tail, and NaN-scale inference path.
- **Rejected alternatives:**
  - Sequential back-to-back benchmarks (`all f32`, then `all q8`, then `all q4`): vulnerable to thermal throttling and background-load shifts between blocks.
  - Only flipping random bytes in `q4` files during fuzzing: would rarely isolate `NaN`-scale inference (because random flips in packed bytes often trip the code-0 check at load time before reaching the forward pass).

## W3-D5 — Pre-deinterleaved `x` and hoisted `-8 * sum(x)` group bias in NEON `q4` matvec and SwiGLU
- **Timestamp:** 2026-12-20 21:30:27 IST
- **Chose:** For `group_size % 32 == 0` and `cols <= 4096` on AArch64 NEON, pre-deinterleave `x` once per `matvec_range` / `swiglu_q4_range` call into stack-allocated `xe[cols/2]` and `xo[cols/2]` (using `vld2q_f32` once outside the row loop) and precompute `neg8_xsum[g] = -8.0f * sum(x_g)`. Inside the 2-row tiled inner loop (and fused `w1`/`w3` SwiGLU loop), load 16 packed bytes (`vld1q_u8`, 32 columns) per iteration, unpack unsigned nibbles `1..15` with `vandq_u8`/`vshrq_n_u8`, widen unsigned `u8 -> u16 -> u32 -> f32` with plain `vld1q_f32` loads on `xe`/`xo`, and apply `+ neg8_xsum[g]` once per group. Keep the general `dot_q4_row` fallback for `group_size % 32 != 0` or `cols > 4096`.
- **Why:** Initial measurement showed the per-16-col `vld1_u8` + `vsub_s8` + `vld2q_f32` inner loop ran at 112 tok/s vs `q8`'s 159 tok/s (1T) because `vsub_s8` and `vld2q_f32` added ~30% extra NEON instructions per weight. Hoisting both deinterleaving and the `-8` bias out of the row loop eliminates `vsub` and `vld2q_f32` from the hot loop, fuses `w1`/`w3` `x` loads in `swiglu_q4_range`, raises `q4` 1T speed to match `q8` within ~3% while keeping `q4_max_diff = 5.960e-07` in `--selftest` (167× below `1e-4`), and uses only 16.5 KiB of stack (`4096/2 * 2 + 4096/32` floats).
- **Rejected alternatives:**
  - Leaving `vld2q_f32` and `vsub_s8` inside the row loop: left `q4` ~30% slower than `q8` on single-threaded decode.
  - Dynamically allocating `xe`/`xo` on the heap per matvec: adds `malloc`/`free` contention across 8 worker threads on every layer dispatch.

## W3-D6 — Two-track Literal & Intent review hardening (cross-thread bit-determinism, exact signed bias, AVX2 alignment safety, expanded `--selftest` & tests)
- **Timestamp:** 2026-12-20 21:40:01 IST
- **Chose:**
  1. Replace `W3-D5`'s hoisted `-8 * sum(x)` unsigned rewrite with direct 16-byte `vsubq_s8(..., 8)` inside both `q4_dot_pair_prepped_neon` and a matching `q4_dot_single_prepped_neon` (keeping pre-deinterleaved `xe`/`xo` sequential loads and removing the `(r_end - r_start) >= 2U` guard). Every thread count (including odd row chunks like `--threads 3/5/6/7`) now executes the exact same signed `(code - 8) * x` 32-col accumulation order, restoring 100% bit-for-bit cross-thread determinism and eliminating DC-offset cancellation and `(+Inf)+(-Inf)` overflow edge cases.
  2. Replace misaligned `(const __m128i *)` pointer casts in AVX2 8-byte/4-byte loads (`dot_q4_row`, `matvec_range` q4, and `dot_q8_row` 8-byte tail) with strict C11 `memcpy` into `int64_t`/`int32_t` + `_mm_cvtsi64_si128`/`_mm_cvtsi32_si128` (zero alignment UB).
  3. Expand `--selftest` in `runtime/simd_kernels.h` to check `isfinite(dr)` on all direct `dot_*` checks, exercise `swiglu_q4_range`, test `cols = 4160 > XLM_Q4_PREP_MAX_COLS`, test single-row chunks (`rows = 1`), zero scales, and non-zero-mean `x` (`+2.5` bias).
  4. Use a sentinel default in `export_xlm` so explicit conflicting `quant="f32", weight_type="q4"` raises `ValueError` symmetrically, and reject non-`int` `group_size` (e.g. `64.0`) cleanly.
  5. Harden `test_12..test_14` (fresh-clone-safe `xlm_preW3` check unless `XLM_REQUIRE_PREW3=1`, independent raw-byte wire-format golden check, `--threads 3 == ST` bit-exact check, `group_size=16` model check, and `layers.0.w2` code-0 rejection) and key `fuzz.py` checkpoints on `(seed, file_cases, cli_cases, q4_cases, batch_size)` with `UBSAN_OPTIONS=...:abort_on_error=1`.
- **Why:** Independent read-only Literal and Intent reviews flagged NEON odd-chunk thread-count divergence and bias-hoisting cancellation (High/Medium), AVX2 pointer-cast alignment UB, missing `isfinite(dr)` / `swiglu_q4_range` selftest coverage, asymmetric `quant`/`weight_type` conflict detection, and narrow test gaps. Fixing all of them together closes every review item cleanly.
- **Rejected alternatives:**
  - Keeping `-8 * sum(x)` hoisting and only adding a single-row unsigned helper: would fix thread determinism but leave DC-offset precision loss and `(+Inf)+(-Inf)` edge cases when `vsubq_s8` on 16-byte vectors costs only 2 ops per 32 weights.


---

# Contract W4 Decisions (`contracts/W4_runtime_chat.md`)

## W4-D1 — Exact-string, fail-closed special token lookup in `.vocab` (position- and count-independent)
- **Timestamp:** 2026-12-20 22:06:17 IST
- **Chose:** Add `vocab_find_special(const Vocab *v, const char *token, uint32_t *out_id)` in `runtime/bpe_encode.h` returning `VOCAB_LOOKUP_OK`, `VOCAB_LOOKUP_NOT_FOUND`, or `VOCAB_LOOKUP_AMBIGUOUS`. For `.vocab` v2 files with `vocab_size >= 256`, scan strictly the special-token slice `[256 + n_merges, vocab_size)` for an exact byte match; for `.vocab` v1 files (or `vocab_size < 256`), scan `[0, vocab_size)`. Require exactly one match; fail closed with a clear error message and exit code `1` if the token is missing or duplicated, or if `--vocab` was not provided.
- **Why:** Satisfies W4 Required #1/#2 and the D23 Addendum (16 special tokens, never assuming a count or fixed index). Restricting v2 lookups to `[256 + n_merges, vocab_size)` matches `Tokenizer._special_to_id` exactly so even a crafted v2 file with a BPE merge spelling `<|eos|>` cannot shadow the real special token, while v1 support preserves `--ids --stop-eos` compatibility with v1 sidecars.
- **Rejected alternatives:**
  - Hardcoding special token offsets relative to `vocab_size` (e.g., `vocab_size - 4` for `<|eos|>`): directly violates the contract and breaks immediately across 5-special vs. 16-special D23 tokenizers.
  - Scanning `[0, vocab_size)` unconditionally on v2 files and taking the first match: could match a synthetic merge entry instead of the special-token section.

## W4-D2 — `--stop-eos` and `--chat` output contract and shared prompt builder
- **Timestamp:** 2026-12-20 22:06:17 IST
- **Chose:**
  1. `--stop-eos` is strictly opt-in; without it, existing `--ids`, `--text`, and `--text-file` runs execute the exact same loop and print all `--steps` tokens (byte-identical to `runtime/xlm_preW4`). With `--stop-eos`, generation terminates immediately after sampling `eos_id` (without feeding `eos_id` back into `forward_token`), `ids:` includes the sampled `eos_id`, `text:` decodes `gen_ids[0 .. n_generated - 1]` omitting only the trailing `eos_id`, and `--bench` statistics use `n_generated` rather than `steps`.
  2. `--chat "<user text>"` requires a v2 `.vocab` file (enforcing all W2 protections: explicit `--vocab`, `vocab_sha256` match or warn-once, `vocab_size` match), implies `--stop-eos`, looks up `<|user|>`, `<|assistant|>`, and `<|eos|>` fail-closed, rejects combination with `--ids`, `--text`, `--text-file`, `--encode-only`, `--encode-batch`, or `--selftest`, and keeps the standard `ids: ...\ntext: ...\n` stdout format where `text:` prints only the generated assistant text without prompt role tokens or trailing `<|eos|>` (and prints any other generated special such as `<|calc|>` as its literal string, per the W4 Addendum).
  3. Build the chat prompt via one shared helper `build_chat_prompt_ids()` used by both `--chat` inference and `--chat-ids-only`: look up `<|user|>`, `<|assistant|>`, `<|eos|>`; encode `"\n"` separately via `bpe_encode_utf8`; encode `user_text` separately with `allow_special=False` (`bpe_encode_utf8`, bounded to `model.max_seq - overhead` during inference, and allowing empty `""` user text); and concatenate `[user_id] + nl + user_ids + nl + [assistant_id] + nl`.
- **Why:** Encoding `"\n"` and `user_text` separately matches `train/sft/template.py`'s `prompt_ids(tok, text)` exactly even when `user_text` starts or ends with `\n` or `\r` (avoiding cross-boundary `[\r\n]+` merges). Keeping `ids: ...\ntext: ...\n` consistent across `--ids`, `--text`, `--stop-eos`, and `--chat` ensures `--chat` honors "implies `--stop-eos`" ("The eos token is printed in the `ids:` line, and the eos text is not printed") and stays cleanly parseable for downstream W6 (`--chat --calc`). Checking `overhead >= max_seq` before calling `bpe_encode_utf8` also avoids passing `max_tokens = 0` (which means unlimited in `IdVec`).
- **Rejected alternatives:**
  - Concatenating `"\n" + user_text + "\n"` before BPE encoding: diverges from `train.sft.template.prompt_ids()` whenever `user_text` has leading or trailing `\n`/`\r`.
  - Printing raw text without `ids:` / `text:` prefixes in `--chat`: conflicts with `--chat` implying `--stop-eos` ("The eos token is printed in the `ids:` line, and the eos text is not printed") and breaks consistent CLI stdout parsing.

## W4-D3 — `--chat-ids-only` standalone parity mode
- **Timestamp:** 2026-12-20 22:06:17 IST
- **Chose:** Add `--chat-ids-only` to run `build_chat_prompt_ids()` without loading a `.xlm` model or requiring `--steps`. Usage: `xlm --chat-ids-only --vocab <path> --chat "<user text>"` (optional `--bench`). Prints `ids: <comma-separated prompt ids>\n` (matching `--encode-only`), requires `--vocab` and `--chat`, and rejects conflicting inference/encode/selftest flags.
- **Why:** Allows cheap, exact parity verification against `train.sft.template.prompt_ids(tok, text)` across 200+ adversarial user strings through the exact same C helper function that `--chat` inference calls.
- **Rejected alternatives:**
  - Duplicating chat prompt logic in a separate code path or Python wrapper: risks drift between `--chat-ids-only` and actual `--chat` inference.

## W4-D4 — Deterministic EOS-forcing tiny model and dedicated W4 ASan/UBSan fuzzer schedule
- **Timestamp:** 2026-12-20 22:06:17 IST
- **Chose:**
  1. In `runtime/test_runtime.py`, add `test_15` (frozen byte-identity against `runtime/xlm_preW4` across `--ids`, `--text`, `--text-file`, `--encode-only`, `--encode-batch`, `--dump-logits`, `--selftest`, including an EOS-emitting model without `--stop-eos`), `test_16` (`--chat-ids-only` parity across 250+ user strings including adversarial `<|user|>`, `<|assistant|>`, `<|eos|>`, `<|calc|>`, empty/whitespace, leading/trailing `\r\n`, emoji, CJK/Hindi, and all NUL-free ASCII control characters `\x01..\x1f`, `\x7f`, plus fail-closed error checks for missing/ambiguous specials, v1 vocab, invalid UTF-8, and conflicting flags), and `test_17` (a deterministic 1-layer SwiGLU shift-register tiny model in `f32`/`q8`/`q4` whose weights force `O -> <|calc|> -> K -> <|eos|> -> ! -> ! ...` at an exact step, testing `--stop-eos` at step 0, mid-generation, non-reaching `--steps`, `--chat` end-to-end with literal `<|calc|>` output, `--dump-logits` row counts, and `--bench`, all under ASan/UBSan).
  2. In `runtime/fuzz.py`, add `--chat-cases <N>` (default `0`, included in checkpoint keys) exercising hostile `--chat` / `--chat-ids-only` strings (special tokens, invalid UTF-8 argv bytes, control chars, `max_seq` boundaries), `--stop-eos` across `f32`/`q8`/`q4` including the deterministic EOS-forcing seed model, missing/ambiguous-special vocabs, corrupted `.xlm`/`.vocab` with `--chat`/`--stop-eos`, and every forbidden flag combination.
- **Why:** A 1-layer orthogonal-basis SwiGLU shift-register model (`dim=8, ffn=8, group_size=8`) forces exact deterministic transitions across `f32`, `q8`, and `q4` simultaneously, proving both early stopping and literal non-EOS special rendering (`<|calc|>`) without depending on random logits. Adding `--chat-cases` keeps existing `fuzz.py` invocations unchanged while letting us run >=10,000 dedicated W4 ASan/UBSan cases cleanly.
- **Rejected alternatives:**
  - Relying on random weights and searching for a seed that happens to emit `<|eos|>`: brittle across vocab sizes/quantization modes and does not test step-0 EOS, mid-sequence EOS, and literal `<|calc|>` cleanly in one model.

## W4-D5 — Two-track Literal & Intent review hardening
- **Timestamp:** 2026-12-20 22:17:38 IST
- **Chose:**
  1. Reject `--stop-eos` when combined with `--chat-ids-only` (matching `--encode-only` and `--selftest` fail-closed behavior) and add test + fuzz coverage for that conflict.
  2. Skip allocating the 1.38 MB `BpePieceCache` in `bpe_encode_utf8()` when `utf8_len <= 1U` (since `piece_len == 1U` bypasses the cache), eliminating wasted zeroing on every `encode("\n")` inside `build_chat_prompt_ids()`.
  3. Expand `test_16` with a trained tokenizer that explicitly contains `\n\n` and special-substring (`<|`, `|>`, `assistant`, `user`, `eos`, `calc`) BPE merges (40 strings under ASan/UBSan) and tighten CSV parsing to reject stray empty fields; add an explicit `--text "\n" --stop-eos` assertion in `test_17`; include `timeouts == 0` in `fuzz.py --replay` exit status.
- **Why:** Independent read-only Literal (0 Critical, 0 High, 0 Medium, 4 Low) and Intent (0 Critical, 0 High, 2 Medium, 3 Low) reviews flagged `--chat-ids-only --stop-eos` asymmetry, `\n\n`/special-substring merge test coverage, the 1-byte cache allocation, loose CSV parsing in `test_16`, missing `--text --stop-eos` unit assertion, and `--replay` timeout exit check. Fixing all of them closes every review item cleanly on the final binaries.
- **Rejected alternatives:**
  - Leaving `--chat-ids-only --stop-eos` accepted as a no-op: inconsistent with `--encode-only --stop-eos` and `--selftest --stop-eos` failing closed.


---

# Contract W6 Decisions (`contracts/W6_runtime_calc.md`)

## W6-D1 — `calc/vectors.jsonl` count note (77 vs. 79) and `runtime/calc.h` exact-parity parser design
- **Timestamp:** 2026-12-20 22:48:42 IST
- **Reference discrepancy note (Process Rules):** `contracts/W6_runtime_calc.md` refers to "79 `{input, output}` pairs" in `calc/vectors.jsonl`, whereas the read-only reference `calc/vectors.jsonl` (and `VECTOR_INPUTS` in `calc/calc.py`) actually contains **77** pairs (`calc/test_calc.py` `test_3_runtime_vectors_current` confirms `calc/vectors.jsonl` matches `VECTOR_INPUTS` exactly). Per contract scope rules, `calc/` was never modified; every parity test and `REPORT_W6.md` reports the exact measured count (`77/77`).
- **Chose:** Implement `calc_eval(const char *expr, char *out, size_t outsz)` and length-explicit `calc_eval_len(const char *expr, size_t len, char *out, size_t outsz)` in a standalone C11 header `runtime/calc.h` (zero POSIX dependencies, no `system`/`eval`/dynamic code):
  1. Hand-written recursive-descent parser mirroring `calc/calc.py` line-for-line (`MAX_LEN = 200`, `MAX_DEPTH = 32` incremented/decremented in `expr`, unary `+/-`, and right-associative `power`; whitespace strictly `' '` and `'\t'`; locale-independent ASCII digit/alpha/alnum checks; `-1` EOF sentinel so embedded NUL bytes inside `calc_eval_len` fail as unexpected characters just like Python).
  2. Exact IEEE-754 hex-float constants `CALC_PI = 0x1.921fb54442d18p+1` and `CALC_E = 0x1.5bf0a8b145769p+1`; all 19 reference functions using the same `libm` calls (`sqrt`, `pow`, `fabs`, `exp`, `log`, `log10`, `log2`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `floor`, `ceil`); `cbrt(x)` as `(x != 0.0) ? copysign(pow(fabs(x), 1.0 / 3.0), x) : 0.0`; `floor`/`ceil` normalizing `-0.0` to `+0.0` to match Python `float(math.floor(-0.0)) == +0.0`; ascending double factorial `1*2*...*n` for integers `0..170` with `isfinite(f) && fabs(f) <= 1e300` checked after every multiply (passing `166!`, rejecting `167!`).
  3. Number parsing via `strtod()` without rejecting `errno == ERANGE` on underflow (so `1e-400` yields `0.0` -> `"0"`, while overflow to `HUGE_VAL` is rejected by `calc_check`). Formatting: `"error"` on any error; `%" PRId64` when `x == floor(x) && fabs(x) < 1e15` (turning `-0.0` into `"0"`); otherwise `snprintf(out, outsz, "%.10g", x)`. `calc_eval()` uses a bounded length scan up to `CALC_MAX_LEN + 1` bytes so arbitrarily long inputs fail in O(1) time.
- **Why:** Guarantees byte-for-byte parity with `calc/calc.py` on all 77 vectors and 22,000+ generated/adversarial inputs (including embedded NULs, underflow, signed zero, and exact `MAX_DEPTH`/`MAX_LEN` boundaries) with bounded stack depth and zero undefined behavior.
- **Rejected alternatives:**
  - Checking `errno == ERANGE` on `strtod()`: wrongly turns valid subnormal underflows like `1e-400` into `"error"` instead of `"0"`.
  - Using `strlen()` inside `calc_eval()` or `'\0'` as EOF inside the parser: wastes time scanning multi-megabyte inputs and mishandles embedded `0x00` byte tokens decoded from BPE token sequences.

## W6-D2 — `--calc` tool loop, `MAX_CALLS = 16`, dynamic `max_seq` guard, and frozen non-`--calc` isolation
- **Timestamp:** 2026-12-20 22:48:42 IST
- **Chose:**
  1. Keep `--calc` strictly opt-in and leave the `!use_calc` autoregressive decode loop in `runtime/xlm.c` untouched so every pre-W6 invocation (including `--stop-eos`, `--chat`, `--chat-ids-only`, and models emitting `<|calc|>`/`<|result|>` without `--calc`) remains byte-identical to `runtime/xlm_preW6`.
  2. When `--calc` is enabled, require a `.vocab` v2 file with BPE merges and look up `<|calc|>`, `<|result|>`, and `<|end_calc|>` by exact string via `lookup_special_or_fail()` (failing closed on missing or duplicate specials, even with `--steps 0`).
  3. Implement `calc_tool_output()` matching `train/sft/template.py` `tool_output(tok, generated)` exactly: scan backwards over `gen_ids[0 .. n_gen - 2]` for `<|calc|>` before any `<|end_calc|>` or `<|result|>`; if found, copy raw token bytes into a fixed 200-byte stack buffer rejecting any byte `>= 0x80` or total length `> 200` as `"error"` (mathematically equivalent to Python's `tok.decode(..., errors="replace")` + `isascii()` + `len <= 200`, with zero heap allocation for expression decoding); otherwise evaluate as `"error"`; encode the result via `bpe_encode_utf8(..., allow_special=False)` and append `<|end_calc|>`.
  4. Exclude appended tool tokens from `--steps` (counting only `model_steps` toward `--steps` and indexing `--bench`'s `decode_times` by `model_steps`), grow `gen_ids` dynamically via `gen_push_many()`, stop generation cleanly (exit `0`) with a clear stderr note on the 17th `<|result|>` (`calc_calls > 16`, matching `evaluate/checkpoints.py` `MAX_CALLS = 16` without appending a 17th tool output) or if feeding pending tokens would exceed `model.max_seq`, and print all `gen_ids` in `ids:` and their decoded bytes (omitting only trailing `<|eos|>` if `stopped_on_eos`) in `text:`.
- **Why:** Matches `train/sft/template.py` `tool_output()` and `evaluate/checkpoints.py` loop termination rules exactly while preventing KV-cache buffer overflows when tool outputs push sequence length toward `max_seq` and preventing `decode_times` heap OOB under `--calc --bench`.
- **Rejected alternatives:**
  - Rewriting `text:` into `readable()` `"expr = result"` prose inside `xlm`: not requested by Contract W6 (which specifies `tool_output()` only) and breaks exact token-stream transparency established in W4.
  - Using a single unified loop for both `!use_calc` and `use_calc`: adds unnecessary risk to the frozen pre-W6 path when a clean `if (!use_calc) ... else ...` branch guarantees zero frozen drift.

## W6-D3 — Standalone parity CLI modes (`--calc-eval`, `--calc-eval-batch`, `--calc-tool-only`)
- **Timestamp:** 2026-12-20 22:48:42 IST
- **Chose:** Add `--calc-eval "<expr>"` (required by Contract W6 #3; prints `<result>\n` and exits `0` with no model needed), `--calc-eval-batch <path>` (length-prefixed `[u32_le len][bytes]` batch runner matching W2's `--encode-batch` so 22,000+ expressions including embedded NULs run in <0.1 s under release and ASan), and `--calc-tool-only --vocab <path> --ids <csv>` (calls the exact shared `calc_tool_output()` helper and prints `ids: ...\n` for >=200 synthetic tool-loop parity checks). Fail closed on all conflicting flags (including `--temp`, `--top-p`, `--seed`, `--steps`, `--threads`, `--bench`, model path, and other standalone modes).
- **Why:** Mirrors W2's `--encode-batch` and W4's `--chat-ids-only`, ensuring all parity tests execute the exact same C functions used during live `--calc` inference while keeping `runtime/test_runtime.py` fast (~12.7 s total vs. the 75 s cap).
- **Rejected alternatives:**
  - Spawning 22,000 separate processes inside `test_runtime.py`: would push `test_runtime.py` near or past the 75 s runtime budget (individual `--calc-eval` process spawning is instead exercised 22,000 times in `runtime/fuzz.py` under ASan/UBSan and 77+ times in `test_19`).

## W6-D4 — Deterministic calc-forcing / calc-looping tiny models and dedicated W6 ASan/UBSan fuzzing
- **Timestamp:** 2026-12-20 22:48:42 IST
- **Chose:**
  1. In `runtime/test_runtime.py`, add `test_18` (frozen parity vs. `runtime/xlm_preW6` across 18 invocations + `f32`/`q8`/`q4` `--chat --dump-logits`, including a calc-emitting model without `--calc` and stderr equality on non-usage runs), `test_19` (77/77 `calc/vectors.jsonl` via direct `--calc-eval` under ASan + 22,000 generated/adversarial expressions via `--calc-eval-batch` under release & ASan + non-zero 1-ulp `%.10g` cross-platform audit on both corpora), `test_20` (250 synthetic `tool_output()` parity sequences across 3 vocabs + 21 fail-closed ASan cases), and `test_21` (deterministic Markov shift-register models across `f32`/`q8`/`q4` testing exact `--steps` budget exclusion, final-step tool call, step-0 no-open-call `"error"`, 16-call ok vs. 17th-call stop with stderr note, dynamic `max_seq` stop, non-zero-attention KV-cache/RoPE logit parity vs. `ref_forward.py`, and `xlm_st`/`xlm_portable` smoke checks).
  2. In `runtime/fuzz.py`, add `--calc-eval-cases` (100% direct `--calc-eval "<expr>"` invocations across grammar walks, adversarial boundaries, ASCII/control noise, and raw binary argv) and `--calc-gen-cases` (70% live non-zero-step `--calc` generation across `--chat`/`--ids`/`--text`, deterministic chain/div-by-zero/16-and-17-call-loop/`max_seq`-40-stop models, plus 30% `--calc-tool-only`, `--calc-eval-batch`, fail-closed specials, flag conflicts, and corrupted `.vocab`/`.xlm`), keyed into checkpoint records.
- **Why:** Deterministic Markov models verify every branch of the `--calc` KV-cache loop reliably across `f32`, `q8`, and `q4` without relying on random weights, while splitting `--calc-eval-cases` (100% direct) and `--calc-gen-cases` (70% live `steps >= 1`) ensures we hit >=20,000 direct `--calc-eval` and >=2,000 live `--calc` generation cases unambiguously under ASan/UBSan.
- **Rejected alternatives:**
  - Mixing batch/conflict cases into `--calc-eval-cases` or putting 50% non-generation cases into a 2,000-case `--calc-gen-cases` run: would under-deliver the required 20,000 `--calc-eval` and 2,000 `--calc` generation counts.

## W6-D5 — Two-track Literal & Intent pre-ship review hardening
- **Timestamp:** 2026-12-20 22:48:42 IST
- **Chose:**
  1. Rebalanced `runtime/fuzz.py` so `--calc-eval-cases` is 100% direct `--calc-eval` and `--calc-gen-cases` is 70% live `steps >= 1` `--calc` generation (adding `calc_loop_maxseq40`, `calc_nested_err` div-by-zero model, and `--text --calc` coverage), running 22,000 `--calc-eval` + 4,000 `--calc-gen` (2,800 live `--calc` generation) + 1,300 regression cases under ASan/UBSan.
  2. Added non-zero-attention KV-cache / RoPE numerical parity check against `ref_forward.py` in `test_21` (`max_abs_diff = 4.768e-07 <= 1e-4`), plus `xlm_st`/`xlm_portable` smoke checks, strict `stderr` comparison in `test_18`, live `--chat --calc` missing-`<|result|>`/`<|end_calc|>` checks in `test_20`, and complete non-zero 1-ulp `%.10g` auditing over both `calc/vectors.jsonl` and the 22,000-expression corpus in `test_19`.
  3. Rejected `--temp`, `--top-p`, and `--seed` on standalone W6 modes (`--calc-eval`, `--calc-eval-batch`, `--calc-tool-only`) in `runtime/xlm.c`, and raised `bpe_encode_utf8()`'s auto-allocated 1.38 MiB `BpePieceCache` threshold in `runtime/bpe_encode.h` from `utf8_len > 1U` to `utf8_len >= 64U` so short 1–17 byte calculator result strings skip allocating and zeroing 1.38 MiB per call.
- **Why:** Independent read-only Literal (0 Critical, 0 High, 1 Medium, 3 Low) and Intent (0 Critical, 2 High, 2 Medium, 3 Low) reviews flagged mixed-bucket fuzzer subsampling, missing live `max_seq`/div-by-zero/`--text --calc` fuzzer paths, missing non-zero-attention KV/RoPE parity check in `test_21`, incomplete 1-ulp corpus reporting in `test_19`, silently ignored sampling flags on W6 standalone modes, and avoidable 1.38 MiB cache allocation per tool call. Fixing all of them closes every review finding on the final verified binaries.
- **Rejected alternatives:**
  - Leaving `BpePieceCache` allocated on every 2–17 byte result encode: harmless for correctness, but wastes 1.38 MiB of `calloc`+zeroing on every calculator tool call.


---

# Contract W5 Decisions (`contracts/W5_windows_linux_x86.md`)

## W5-D1 — Thin OS portability layer in `runtime/platform.h` with zero POSIX calls outside it
- **Timestamp:** 2026-12-20 23:26:51 IST
- **Chose:** Isolate every OS-specific header and syscall in a single header `runtime/platform.h`, leaving zero direct POSIX includes or calls in `runtime/xlm.c`, `runtime/sha256.h`, `runtime/bpe_encode.h`, `runtime/simd_kernels.h`, `runtime/calc.h`, and `runtime/unicode_tables.h`:
  - **Clock & CPU count:** `xlm_now()` (`clock_gettime(CLOCK_MONOTONIC)` on POSIX; `QueryPerformanceCounter`/`QueryPerformanceFrequency` on Win32) and `xlm_ncpu()` (`sysconf(_SC_NPROCESSORS_ONLN)` on POSIX; `GetActiveProcessorCount(ALL_PROCESSOR_GROUPS)` on Win32).
  - **Threading (guarded by `#ifndef XLM_NO_THREADS`):** `xlm_thread_*`, `xlm_mutex_*`, `xlm_cond_*`, and `xlm_cpu_relax()` (`pthread_*` + inline `yield`/`pause` on POSIX; `_beginthreadex`, `SRWLOCK`, `CONDITION_VARIABLE`, and `_mm_pause()`/`__yield()` on Win32).
  - **File I/O & mmap:** `XlmFile` (`open`/`fstat`/`S_ISREG`/`pread`/`close` on POSIX; `CreateFileW` with `FILE_SHARE_READ|WRITE|DELETE`, `GetFileAttributesW`/`GetFileType`/`GetFileInformationByHandle`/`GetFileSizeEx`, `ReadFile` with `OVERLAPPED` handling `ERROR_HANDLE_EOF`, `CloseHandle` on Win32), `xlm_map_file`/`xlm_unmap` (`mmap`/`munmap` on POSIX; `CreateFileMappingW`/`MapViewOfFile`/`UnmapViewOfFile` on Win32), and `xlm_fopen_wb` (`fopen(path, "wb")` on POSIX; `_wfopen(wpath, L"wb")` on Win32).
  - Preserve POSIX error categories (`XLM_FILE_ERR_OPEN`, `XLM_FILE_ERR_STAT`, `XLM_FILE_ERR_NOT_REGULAR`, `XLM_FILE_ERR_NEGATIVE_SIZE`) and `strerror(errno)` verbatim so every macOS stderr message stays byte-identical to `runtime/xlm_preW5`.
- **Why:** Satisfies W5 Required #1 and Frozen without altering any POSIX runtime path or error string on macOS/Linux.
- **Rejected alternatives:**
  - Scattering `#ifdef _WIN32` blocks throughout `xlm.c`, `sha256.h`, and `bpe_encode.h`: violates Required #1 ("After this change, `xlm.c` and the headers make no direct POSIX calls").
  - Keeping `fopen(dump_logits_path, "wb")` on Windows: uses `CP_ACP` and breaks non-ASCII UTF-8 paths (`café_日本語_🚀`).

## W5-D2 — Windows `wmain` UTF-16→UTF-8 conversion, binary stdio (`_O_BINARY`), and strict UTF-8 path handling
- **Timestamp:** 2026-12-20 23:26:51 IST
- **Chose:**
  1. Under `#ifdef _WIN32`, define `int wmain(int argc, wchar_t **wargv)` calling `xlm_init_stdio_binary()`, converting every argument with `WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, ...)`, running the shared `xlm_main(argc, utf8_argv)`, and freeing all converted strings before exit. Ill-formed UTF-16 surrogates fail closed with exit code `1`.
  2. Set both `stdout` and `stderr` to binary mode via `_setmode(fd, _O_BINARY)` (after checking `fd = _fileno(...) >= 0` to avoid UCRT invalid-parameter aborts on detached handles) without mutating the parent console code page (`SetConsoleOutputCP`). This guarantees raw UTF-8 bytes and LF (`\n`, never `\r\n`) on `ids:`, `text:`, `--encode-only`, `--encode-batch`, `--chat-ids-only`, `--calc-eval`, `--calc-eval-batch`, `--calc-tool-only`, `--selftest`, and stderr across macOS, Linux, and Windows.
  3. Convert every UTF-8 file path to UTF-16 via `MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, ...)` before `CreateFileW` and `_wfopen(..., L"wb")` so paths containing non-ASCII characters open and write reliably on Windows regardless of system locale.
- **Why:** Satisfies Himank's decision #4 and W5 Required #2 cleanly with zero `\r\n` drift across platforms and fail-closed UTF-16/UTF-8 decoding.
- **Rejected alternatives:**
  - Leaving Windows `stdout` in text mode (`_O_TEXT`): translates `\n` to `\r\n` on `ids:` and `text:` lines, breaking cross-platform stdout byte parity and `--encode-batch`/`--calc-eval-batch` parsers.
  - Calling `SetConsoleOutputCP(CP_UTF8)` without restoring on exit: leaks global console state into the user's `cmd.exe` session.

## W5-D3 — Build scripts: Linux `gcc`/`clang` Makefile targets and Windows `clang-cl` `build_windows.bat`
- **Timestamp:** 2026-12-20 23:26:51 IST
- **Chose:**
  1. Keep all existing macOS `runtime/Makefile` targets (`all`, `single`, `portable`, `asan`, `x86_avx2`) unchanged (`-Werror` clean) and add `platform.h` to `HDRS` plus Linux x86-64 targets `linux-gcc` (`xlm_gcc_portable`, `xlm_gcc_avx2`, `xlm_gcc_asan`), `linux-clang` (`xlm_clang_portable`, `xlm_clang_avx2`, `xlm_clang_asan`), and `linux-all`.
  2. Create `runtime/build_windows.bat` (CRLF line endings) using `clang-cl` with `/nologo -m64 /std:c11 /W4 /WX /MT /D_CRT_SECURE_NO_WARNINGS` to build `xlm.exe` (`/DXLM_NO_SIMD`), `xlm_avx2.exe` (`/arch:AVX2 /clang:-mfma`), `xlm_st.exe` (`/DXLM_NO_SIMD /DXLM_NO_THREADS`), and `xlm_asan.exe` (`/O1 /Zi /clang:-fno-omit-frame-pointer -fsanitize=address`). Include `xlm_st.exe` in addition to the 3 required Windows executables so `test_runtime.py` exercises `-DXLM_NO_THREADS` on Windows too.
  3. Flatten `vswhere.exe` / `vcvars64.bat` / `clang-cl` discovery with `goto` labels (avoiding `cmd.exe` parse-time `%VAR%` expansion inside parenthesized blocks) and copy `clang_rt.asan_dynamic*.dll` beside `xlm_asan.exe` (because `clang-cl -fsanitize=address` on Windows links the dynamic ASan runtime DLL even with `/MT`).
- **Why:** Satisfies Himank's decisions #1–#2 and W5 Required #3; eliminates three real Windows CI failure modes caught during review (parse-time `%VSWHERE%` bug, missing ASan runtime DLL `0xC0000135`, and x86-32 `clang-cl` `/Oy-` / target mismatch).
- **Rejected alternatives:**
  - Using `/Wall` in `clang-cl`: maps to `-Weverything` and fails on Windows SDK headers (`/W4 /WX` is the standard strict `-Wall -Wextra -Werror` equivalent in `clang-cl`).
  - Relying on `PATH` for `clang_rt.asan_dynamic-x86_64.dll`: breaks in subsequent CI steps after `build_windows.bat`'s `setlocal` exits.

## W5-D4 — Deterministic 3×3×3 cross-platform logits contract in `runtime/xcheck.py`
- **Timestamp:** 2026-12-20 23:26:51 IST
- **Chose:** Implement `runtime/xcheck.py` (`dump`, `compare`, `self-check`, `calc-parity`) using 3 fixed models generated from pure `uint64` SplitMix64 arithmetic (independent of NumPy's RNG distribution internals across versions/OSes):
  - `m1_small_gs64` (`dim=128, L=3, H=4, ffn=256, V=320, max_seq=128, gs=64`)
  - `m2_medium_gs32` (`dim=256, L=4, H=8, ffn=512, V=512, max_seq=128, gs=32`)
  - `m3_tail_gs24` (`dim=72, L=2, H=6, ffn=120, V=288, max_seq=128, gs=24` — exercises non-16-multiple AVX2 tail paths)
  across 3 fixed prompts (`p0_len1`, `p1_len7`, `p2_len37` — triggering `pos >= 32` parallel attention) × 3 weight formats (`f32`, `q8`, `q4`) = 27 cases (181,440 floats total, ~3.65 MB uncompressed JSON). Each case records `model_sha256`, `greedy_tokens`, and all prefill + decode logits; `compare` asserts the exact canonical 27-key set, identical `model_sha256`, identical `greedy_tokens`, and `max_abs_diff <= 1e-4`.
- **Why:** Guarantees every platform compares logits from bit-identical `.xlm` files while covering standard, medium, and tail SIMD kernel paths plus parallel attention.
- **Rejected alternatives:**
  - Using `np.random.default_rng().normal()`: tightly coupled to NumPy's Ziggurat implementation and lacks a `model_sha256` cross-platform invariant check if NumPy versions drift.

## W5-D5 — GitHub Actions workflow `.github/workflows/runtime-x86.yml`, documented x86 skips, and offline-SHA disclosure
- **Timestamp:** 2026-12-20 23:26:51 IST
- **Chose:**
  1. Author `.github/workflows/runtime-x86.yml` with `permissions: contents: read`, job-level `ASAN_OPTIONS`/`UBSAN_OPTIONS`, explicit `$PSNativeCommandUseErrorActionPreference = $true` + `$LASTEXITCODE` checks on every PowerShell command, Python `3.14` (matching pinned Unicode `16.0.0` in `runtime/unicode_tables.h`) + `numpy==2.5.5`, and both `ubuntu-latest` and `windows-latest` jobs covering every bullet of W5 Required #4.
  2. Document all platform-specific test skips in both `.github/workflows/runtime-x86.yml` and `runtime/test_runtime.py`:
     - `test_01_numpy_vs_mlx_cpu`: skipped on non-Darwin (MLX is macOS Apple Silicon only).
     - `test_12`/`test_15`/`test_18`/`test_22` pre-W* baseline comparisons: skipped on non-Darwin or when macOS `xlm_preW*` binaries are absent.
     - `test_16` & `test_19` raw non-UTF-8 `bytes` in argv: POSIX-only (Win32 `CreateProcessW` uses UTF-16 `LPCWSTR`); on `win32`, invalid UTF-8 rejection is tested via `--text-file` and `--calc-eval-batch` instead.
  3. **UNVERIFIED offline disclosure:** Because W5 prohibits network access, the 3 pinned action SHAs (`actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683`, `actions/setup-python@a26af69be951a213d495a4c3e4e4022e16d87065`, `actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02`) and all x86/Windows build/execution outcomes are **UNVERIFIED until CI runs** (verify the 3 SHAs via `git ls-remote` before first push).
  4. **Off-limits `.gitignore` note:** `.gitignore` is outside W5's write scope and currently does not ignore `runtime/xlm_preW*`, `runtime/xlm_gcc_*`, `runtime/xlm_clang_*`, `runtime/*.exe`, `runtime/*.dll`, `runtime/*.obj`, `runtime/*.pdb`, or `runtime/*.ilk`; Himank/Rook should add those patterns before pushing to GitHub.
- **Why:** Satisfies W5 Required #4/#6 and Process rules transparently without fabricating online verification or touching off-limits files.
- **Rejected alternatives:**
  - Using unpinned `@v4`/`@v5` tags: violates W5 Required #4 ("pinned action versions by full commit SHA").
  - Adding a third-party `msvc-dev-cmd` action: increases supply-chain surface and unverified SHAs when `vswhere.exe` + `vcvars64.bat` is built into `windows-latest`.

## W5-D6 — Two-track Literal & Intent pre-ship review hardening
- **Timestamp:** 2026-12-20 23:26:51 IST
- **Chose:**
  1. Fixed `test_02` and `test_13` in `runtime/test_runtime.py` so MT-vs-1T (and `--threads 3`) bit-exactness (`np.array_equal`) compares the primary binary against itself (`--threads 4/3` vs `--threads 1`), while `xlm_st` compares bit-exact against `xlm_bin` only when both share the same `--selftest` backend and otherwise against `xlm_portable` (plus `<= 1e-4` vs `ref_forward`). Without this fix, AVX2+FMA `xlm_bin` vs scalar `xlm_st` would have failed `np.array_equal` deterministically on both Linux and Windows CI.
  2. Fixed `runtime/build_windows.bat` parse-time `%VSWHERE%` expansion (`goto` labels), added `-m64`, replaced x86-32-only `/Oy-` with `/clang:-fno-omit-frame-pointer`, and added `clang_rt.asan_dynamic*.dll` staging next to `xlm_asan.exe`.
  3. Hardened `.github/workflows/runtime-x86.yml` with job-level `ASAN_OPTIONS`/`UBSAN_OPTIONS` and `$PSNativeCommandUseErrorActionPreference = $true` + explicit `$LASTEXITCODE` checks in every `pwsh` step, plus `stderr` sanitizer checks and raw-bytes CRLF rejection in `runtime/verify_encoder.py`.
  4. Expanded `test_22` frozen parity vs `runtime/xlm_preW5` to 35 invocations (full `f32`/`q8`/`q4` matrix across `--ids`, `--text`, `--text-file`, `--stop-eos`, `--chat` without `--calc`, and `--chat --calc`, plus `--sha256` ok/bad, unrecorded `vocab_sha256` warn-once, `f32`/`q8`/`q4` `--dump-logits`, and all `--bench` field keys `BENCH`, `ENCODE`, `ENCODE_BATCH`, `CHAT_IDS`), used LF `write_bytes` for Windows newline safety, gated `xlm_preW*` on `sys.platform == "darwin"`, guarded `_fileno() >= 0` before `_setmode()` in `runtime/platform.h`, moved `#include "platform.h"` first in `sha256.h`/`bpe_encode.h`, guarded `argv[0] == NULL` in `xlm.c`, and asserted the canonical 27-key set in `xcheck.py`.
- **Why:** Independent read-only Literal (2 Critical, 1 High, 3 Medium, 4 Low) and Intent (1 Critical, 3 High, 2 Medium, 2 Low) reviews caught deterministic x86 CI failures and edge cases before any CI run. Every Critical, High, Medium, and Low finding is resolved and re-verified on macOS.
- **Rejected alternatives:**
  - Leaving `test_02`/`test_13` asserting `np.array_equal(avx2, scalar)`: guaranteed failure on first x86-64 CI run.

## W7

Contract `contracts/W7_windows_rss.md`: peak memory on Windows x86-64 in `runtime/rss_check.py` without a new dependency.

### W7-D1 — Baseline captured before any edit
- **Timestamp:** 2026-12-21 01:11:04 IST
- **Chose:** Ran the unmodified `.venv/bin/python runtime/rss_check.py --bin runtime/xlm --threads 4` first (exit 0): q8 118.17 / 185.66 MiB, q4 65.66 / 133.19 MiB, all PASS. Kept pristine copies of `rss_check.py` and `runtime-x86.yml` in the conversation scratch dir to diff against after the edit.
- **Why:** "Same four rows as before" needs a measured "before", not the contract's quoted values alone. The baseline is within ±0.03 MiB of the contract's numbers.

### W7-D2 — Windows path via `subprocess.Popen` + `ctypes` `psapi.GetProcessMemoryInfo` on `Popen._handle`
- **Timestamp:** 2026-12-21 01:11:04 IST
- **Chose:**
  1. A new `elif system == "Windows": return _peak_kib_windows(cmd)` branch. The `Linux` and `Darwin` branches and the shared rc/regex failure check below them are untouched text.
  2. `_peak_kib_windows` starts the binary with `subprocess.Popen(cmd, stdout=PIPE, stderr=PIPE, encoding="utf-8", errors="replace")`, calls `communicate()` (which waits), then calls `GetProcessMemoryInfo` on `p._handle` while `p` is still referenced, so the handle is open. CPython's Windows `Popen` closes `_handle` only in `Handle.__del__` when the `Popen` is finalized (checked in the 3.14.11 stdlib source: `__exit__`, `wait`, and `communicate` do not close it), and an open handle keeps the exited process object and its counters alive.
  3. `communicate()` instead of a bare `wait()`: both pipes are drained, so a chatty binary can't deadlock on a full pipe buffer. Output is captured like the Linux and macOS paths (`capture_output=True`) so the failure message can show the stderr tail.
  4. `encoding="utf-8", errors="replace"` instead of `text=True`: the Windows locale codec (cp1252) could raise `UnicodeDecodeError` on stray bytes and crash the run for a reason unrelated to memory. The decoded text is only used for the error message.
  5. `psapi.dll` loaded with `ctypes.WinDLL("psapi", use_last_error=True)`, as the contract names it, with explicit `argtypes`/`restype`. `PROCESS_MEMORY_COUNTERS` declared with `DWORD cb, DWORD PageFaultCount` and eight `SIZE_T` (`c_size_t`) fields; `cb = sizeof(...)` (72 bytes on x64).
  6. Bytes converted with `PeakWorkingSetSize // 1024` to keep `peak_kib`'s KiB return type, matching the macOS path's integer `// 1024`. The truncation is under 1 KiB (under 0.001 MiB).
- **Why:** The contract requires no new dependency, the `Popen` + `psapi` route, and reading before the `Popen` object is released.
- **Rejected alternatives:**
  - `psutil`: forbidden (new dependency).
  - `OpenProcess(p.pid)` after exit to avoid the private `_handle`: an extra handle, extra access-right questions (`PROCESS_QUERY_INFORMATION | PROCESS_VM_READ`), and still depends on `Popen` holding its handle to keep the PID valid. `_handle` is the process handle the contract describes; its absence fails closed (W7-D3).
  - `kernel32.K32GetProcessMemoryInfo`: equivalent, but the contract names `psapi.GetProcessMemoryInfo`.

### W7-D3 — Fail-closed rules on Windows, and the remaining "unsupported OS" refusal
- **Timestamp:** 2026-12-21 01:11:04 IST
- **Chose:** `SystemExit` with a clear `rss_check:` message (non-zero exit) when: (a) `ctypes.WinDLL` or `psapi` can't be loaded; (b) the `Popen` has no `_handle`; (c) `GetProcessMemoryInfo` returns 0 (the message includes `GetLastError` from `ctypes.get_last_error()`); (d) the binary exits non-zero (same message shape as the POSIX paths: rc, command, stderr tail); (e) `PeakWorkingSetSize` is 0. The memory call runs before the rc check, but the rc check is still applied, and no number is returned unless all checks pass. The old `else` branch now covers only systems other than Linux, Darwin, and Windows, and its message changed from "no /usr/bin/time on X" to "no peak-memory method on X". It still refuses rather than reporting a number.
- **Why:** Contract item 1, "fail closed … never report a guessed number". Reading the counters first means the handle-lifetime rule holds no matter which check fails.
- **Rejected alternatives:** Falling back to a `WorkingSetSize` or `PagefileUsage` value when the peak is zero: that would be a substitute number.

### W7-D4 — Windows CI step: `pwsh`, placed right after encoder parity
- **Timestamp:** 2026-12-21 01:12:14 IST
- **Chose:** One new step in `windows-x86_64` only, between "Run BPE encoder parity batch vs tokenizer/bpe.py" and the logits dump step. It uses `shell: pwsh` with the job's standard prologue (`$ErrorActionPreference = "Stop"`, `$PSNativeCommandUseErrorActionPreference = $true`) and an explicit `if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }` after each of the two commands (`xlm_avx2.exe`, then `xlm.exe`, both `--threads 4 --max-mib 1024`). The name says "peak working set (RSS)" because that is what Windows measures. No other line changed (verified by `diff` against the pristine copy: one hunk, 10 added lines, 0 removed). The `linux` job, triggers, permissions, and `uses:`/SHA lines are untouched.
- **Why:** Contract item 2. Every other `pwsh` step in the job uses this exact style. `--bin runtime/xlm_avx2.exe` with forward slashes is the same argument form the existing `xcheck.py` and `verify_encoder.py` steps already pass to `subprocess` on this runner.
- **Not done:** YAML parse check. Neither `pyyaml` nor a YAML tool is in `.venv`, and installing one is outside the contract. The added block copies the indentation of its neighbors.

### W7-D5 — Local verification on macOS, plus a mocked check of the Windows path (scratch only)
- **Timestamp:** 2026-12-21 01:13:27 IST
- **Chose:**
  1. Contract check: `.venv/bin/python runtime/rss_check.py --bin runtime/xlm --threads 4` exits 0 with four PASS rows: q8 118.17 / 185.64, q4 65.67 / 133.19 MiB. Against the pre-edit baseline (W7-D1) the largest change is 0.02 MiB. Against the contract's values the largest gap is 0.03 MiB, well inside ±2 MiB. `diff` against the pristine file shows only 2 removed lines (the old docstring sentence and the old `else` message) and 53 added lines. The `Linux` and `Darwin` branches are byte-identical.
  2. AST check: there is no `python` on this shell's PATH (zsh reports `operation not permitted: python`, and `whence -a python` finds nothing), so the contract's literal `python -c "import ast…"` could not run. I ran the same one-liner with `python3` (3.14 framework) and `.venv/bin/python`: both exit 0.
  3. An extra check beyond the contract: a scratch-only harness (`scratch/mock_windows.py`, not in the repo) replaces `ctypes.WinDLL`/`ctypes.get_last_error` with fakes and gives `Popen` a fake `_handle`, then drives `_peak_kib_windows` through six cases. Happy path: the fake peak 123 MiB + 517 B gives 125952 KiB, and the handle, `cb`, and `psapi`/`use_last_error=True` arrive as expected. API failure: exits with `GetLastError=5`. Zero peak: exits. Child rc=1: exits with the POSIX-style message. Missing `_handle`: exits. Missing `WinDLL`: exits.
  4. Struct size: under the mock, `sizeof(PROCESS_MEMORY_COUNTERS)` is 80 because `wintypes.DWORD` is `c_ulong`, which is 8 bytes on LP64 macOS. On Windows (LLP64) `c_ulong` is 4 bytes, so the size is 72 (the "72 bytes on x64" in W7-D2 refers to Windows). The code passes `sizeof()` for `cb` rather than a literal, so it is correct on Windows either way.
- **Why:** The real Win32 path can't run here. The mock covers wiring and the fail-closed branches, not Win32 behavior.
