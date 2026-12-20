# Report: Contract W2 — C7 Runtime Hardening, 100k Fuzzing, C Text Encoder, and x86-64 AVX2 (`runtime/`)

**Date:** 2026-12-20 19:55:45 IST  
**Owner:** Antigravity  
**Contract:** `contracts/W2_runtime_hardening.md` (building on `contracts/W1_runtime.md` and `SECURITY.md` §6 S1-E / S1-F)  
**Scope:** Strictly `runtime/` only (`xlm.c`, `sha256.h`, `bpe_encode.h`, `unicode_tables.h`, `simd_kernels.h`, `Makefile`, `export.py`, `gen_unicode_tables.py`, `verify_encoder.py`, `fuzz.py`, `test_runtime.py`, `bench_runtime.py`, `FORMAT.md`, `DECISIONS.md` `W2-D1..W2-D6`, `REPORT_W2.md`, plus compiled binaries `xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`, `xlm_x86_avx2`). W1 `runtime/REPORT.md`, `runtime/ref_forward.py`, `data/`, and every file outside `runtime/` were untouched.  
**Host & Toolchain:** Apple M6 (12 cores, 32 GiB unified memory, `arm64-apple-darwin27.3.0`), Apple clang 21.0.0 (`-O3 -std=c11 -Wall -Wextra -Werror`), `.venv/bin/python` (Python 3.14.11, `unicodedata.unidata_version == "16.0.0"`, `numpy` 2.5.5, `mlx`). Zero installs, zero downloads, zero network calls.

---

## 1. Summary of Completed Work Items

1. **S1-E Hardening (`runtime/xlm.c`, `runtime/sha256.h`, `runtime/export.py`, `runtime/FORMAT.md`):**
   - **Pre-allocation header bounds:** `model_load()` reads the 256-byte `.xlm` header into a stack buffer and enforces `1 <= dim <= 8192`, `1 <= n_layers <= 128`, `1 <= n_heads <= 256`, `1 <= ffn_dim <= 65536`, `1 <= vocab_size <= 262144`, `1 <= max_seq <= 32768`, `group_size == 0` (`f32`) or `1 <= group_size <= 4096` dividing `dim` and `ffn_dim` (`q8`), `dim % n_heads == 0` with even `head_dim >= 2`, finite `norm_eps > 0` and `rope_base > 0`, zeroed reserved bytes `80..255`, and overflow-checked exact `expected_size == file_size` **before** calling `mmap()` or any `calloc()`.
   - **Optional `--sha256 <64 hex>`:** In-tree FIPS 180-4 C11 SHA-256 hashes the open `.xlm` file descriptor in 64 KiB stack chunks before loading (and re-verifies the `mmap`'d region to eliminate `pread`-to-`mmap` TOCTOU races), refusing to load on any mismatch or malformed hex digest.
   - **No `.vocab` auto-discovery, frozen stdout (`ids: a,b,c`), & `vocab_sha256` (bytes `48..79`):** Deleted automatic `<model>.vocab` discovery; `.vocab` is loaded only when `--vocab <path>` is given. Both frozen no-vocab callers (`model/memorize.py`: `--ids ... --steps N --temp 0 --threads 8`, and `model/test_model.py`: `--ids ... --steps 0 --threads 1 --dump-logits ...`) emit the exact frozen `ids: a,b,c\ntext: \n` stdout format with zero stderr noise. `export_xlm(..., *, vocab_sha256=None)` writes the 32-byte `.vocab` SHA-256 digest into header bytes `48..79` (`0x00 * 32` when `None`), keeping `.xlm` version `1`. When `--vocab` is passed, non-zero header bytes `48..79` must match the `.vocab` file's SHA-256 or startup is refused; all-zero bytes `48..79` mean no hash was recorded (never a mismatch), emitting one warning strictly to `stderr` (never `stdout`) and continuing. Full binary layouts are documented in `runtime/FORMAT.md`.
2. **S1-F Mutation Fuzzing (`runtime/fuzz.py`):**
   - Deterministic per-case PRNG (`seed=20261220`), batch-checkpointed idempotent execution, and `--replay <case_id>` reproduction.
   - Executed **120,000** cases under `xlm_asan` (`-fsanitize=address,undefined` with `abort_on_error=1`): **100,000** corrupted `.xlm` and `.vocab` file inputs plus **20,000** CLI / `--text` / `--encode-batch` inputs (**0 crashes, 0 sanitizer reports, 0 timeouts, 0 validation bypasses**).
3. **Text Encoding in C (`runtime/gen_unicode_tables.py`, `runtime/unicode_tables.h`, `runtime/bpe_encode.h`, `runtime/verify_encoder.py`):**
   - Extended `.vocab` to `XLV1` `version = 2` (storing BPE merge pairs authenticated by `vocab_sha256`, while preserving `version = 1` compatibility for `--ids` decoding; logged as `W2-D2`).
   - Pinned `unicodedata.unidata_version == "16.0.0"` in `runtime/gen_unicode_tables.py`, verified across all 1,112,064 Unicode scalar values against Python `re` (including `(?i:'s)` matching `U+017F` `ſ`), and generated a 21,376-byte 2-stage O(1) lookup table (`runtime/unicode_tables.h`).
   - Implemented exact `DEFAULT_PATTERN` pre-splitting + hybrid stack/min-heap BPE piece encoding + 4,096-entry direct-mapped piece cache in C (`--text "<string>"`, plus `--text-file`, `--encode-only`, and `--encode-batch`), achieving **0 mismatches** across all 3 required corpora (2,547 total strings / 277,646 tokens).
4. **x86-64 AVX2+FMA SIMD & `--selftest` (`runtime/simd_kernels.h`, `runtime/Makefile`):**
   - Added `#if !defined(XLM_NO_SIMD) && defined(__AVX2__) && defined(__FMA__)` `f32` and `q8` matvec/dot kernels (opt-in via `make xlm_x86_avx2`; portable C11 remains default when `-mavx2 -mfma` is not passed) plus `--selftest` comparing active SIMD against portable C11 across 8 aligned and odd/prime matrix shapes (`group_size` in `{1, 15, 16, 24, 32, 37, 64}`).
   - Cross-compiles warning-free with `-Werror` for `x86_64-apple-macos`. Because this ARM64 Mac has no Rosetta x86 runtime, the x86-64 AVX2 execution path is **UNVERIFIED** until `./xlm_x86_avx2 --selftest` is run on an Intel or AMD machine.

---

## 2. Verbatim Test Suite Output

### 2.1 Fast Runtime Test Suite (`runtime/test_runtime.py`)

Command: `.venv/bin/python -m unittest -v runtime/test_runtime.py` (5.203 s, well within the 75 s limit)

```text
test_01_numpy_vs_mlx_cpu (runtime.test_runtime.TestRuntimeContract.test_01_numpy_vs_mlx_cpu)
Test 1: ref_forward.py matches MLX GPT (bench/bench_mlx.py) on CPU <= 1e-4. ...   [Test 1] full-size numpy vs MLX CPU max abs diff: 4.888e-06
ok
test_02_c_vs_numpy_f32_three_lengths (runtime.test_runtime.TestRuntimeContract.test_02_c_vs_numpy_f32_three_lengths)
Test 2: C f32 runtime matches ref_forward.py at every position (lengths 1, 17, 200). ...   [Test 2] full-size len=  1 C(mt) vs numpy max abs diff: 1.609e-06
  [Test 2] full-size len= 17 C(mt) vs numpy max abs diff: 5.245e-06
  [Test 2] full-size len=200 C(mt) vs numpy max abs diff: 5.484e-06
ok
test_03_kv_cache_matches_full_recompute (runtime.test_runtime.TestRuntimeContract.test_03_kv_cache_matches_full_recompute)
Test 3: Incremental KV-cache generation matches full recompute at every step <= 1e-4. ...   [Test 3] KV cache vs full recompute max abs diff: f32 vs numpy=5.066e-07, f32 vs fresh-C=0.000e+00, q8 vs fresh-C=0.000e+00
ok
test_04_q8_vs_f32_accuracy (runtime.test_runtime.TestRuntimeContract.test_04_q8_vs_f32_accuracy)
Test 4: Full-size q8 vs f32 max abs diff, cosine similarity (>= 0.999), and top-1. ...   [Test 4] full-size q8 vs f32 (64 positions): max_abs_diff=6.4562e-02, cosine_flat=0.999694, cosine_mean=0.999694, cosine_min=0.999644, top1_agreement=100.00%
ok
test_05_determinism_and_greedy_argmax (runtime.test_runtime.TestRuntimeContract.test_05_determinism_and_greedy_argmax)
Test 5: Same seed/settings give identical output; greedy matches numpy argmax; vocab/CLI edges. ...   [Test 5] deterministic sample=[201, 319, 100, 16, 79]..., greedy matches numpy argmax (10/10), real BPE vocab decode verified
ok
test_06_malformed_files_and_asan_ubsan (runtime.test_runtime.TestRuntimeContract.test_06_malformed_files_and_asan_ubsan)
Test 6: Malformed files exit non-zero cleanly (no crash/OOB), verified under ASan/UBSan. ...   [Test 6] 11 malformed .xlm + 4 corrupt .vocab + bad CLI + NaN-weights + f32/q8 MT happy paths clean under release and ASan/UBSan
ok
test_07_w2_header_limits_off_by_one_asan (runtime.test_runtime.TestRuntimeContract.test_07_w2_header_limits_off_by_one_asan)
W2 Test: Every S1-E header limit violated by 1 (plus CLI max_seq caps) rejects cleanly under ASan. ...   [Test 7] 25 header boundary cases + 4 CLI caps verified under ASan/UBSan
ok
test_08_w2_sha256_flag (runtime.test_runtime.TestRuntimeContract.test_08_w2_sha256_flag)
W2 Test: --sha256 loads when matching and refuses when 1 character off. ...   [Test 8] --sha256 exact match (lower/upper) accepted; off-by-1 and malformed hex refused
ok
test_09_w2_vocab_hashing_and_no_autodiscovery (runtime.test_runtime.TestRuntimeContract.test_09_w2_vocab_hashing_and_no_autodiscovery)
W2 Test: No vocab auto-discovery, mismatched vocab refused, unrecorded hash warns once. ...   [Test 9] no auto-discovery, vocab_sha256 match/mismatch, stderr-only warn-once, and frozen stdout verified
ok
test_10_w2_c_text_encoder_parity_500 (runtime.test_runtime.TestRuntimeContract.test_10_w2_c_text_encoder_parity_500)
W2 Test: C BPE text encoder matches Python Tokenizer.encode(allow_special=False) on 500 strings. ...   [Test 10] 500/500 strings (0 mismatches) in release & ASan + end-to-end --text == --ids
ok
test_11_w2_selftest_and_x86_cross_build (runtime.test_runtime.TestRuntimeContract.test_11_w2_selftest_and_x86_cross_build)
W2 Test: --selftest passes on native builds and xlm_x86_avx2 cross-compiled cleanly. ...   [Test 11] --selftest PASS on all 4 native builds; xlm_x86_avx2 built (Mach-O 64-bit executable x86_64)
ok

----------------------------------------------------------------------
Ran 11 tests in 5.203s

OK
```

### 2.2 Acceptance Gate (`model/test_model.py`, Unmodified)

Command: `.venv/bin/python -m unittest model/test_model.py`

```text
.
  MLX vs ref_forward max abs diff: 2.38e-07
  MLX vs C runtime max abs diff: 7.15e-07
.
  loss 6.250 -> 0.489
.
----------------------------------------------------------------------
Ran 3 tests in 0.572s

OK
```

---

## 3. S1-F Mutation Fuzzing Results (100,000 File + 20,000 CLI Cases)

Command: `.venv/bin/python -m runtime.fuzz --file-cases 100000 --cli-cases 20000 --seed 20261220 --workers 8 --batch-size 500`

- **Corrupted `.xlm` & `.vocab` cases executed:** **100,000** (`vocab_mutation`: 26,664; `xlm_bitflip`: 26,668; `xlm_header`: 25,249; `xlm_header_vocab_sha`: 1,418; `xlm_trunc_ext`: 20,001)
- **CLI & `--text` / `--encode-batch` cases executed:** **20,000** (`--steps > max_seq`, prompt length `> max_seq`, non-numeric/overflow/NaN/Inf CLI values, malformed/mismatched `--sha256`, invalid UTF-8 sequences, v1-vocab `--text` rejection, corrupt batch prefixes, boundary valid runs)
- **Total executed under ASan + UBSan (`abort_on_error=1`):** **120,000 cases**
- **Wall time & rate:** **205.86 s** (3 min 25.86 s) at **582.93 cases/s** across 8 workers
- **Result:** **PASS — 0 crashes, 0 AddressSanitizer/UndefinedBehaviorSanitizer reports, 0 timeouts, 0 validation bypasses** (17,862 exit code `0` runs; 102,138 clean error exits)

Verbatim log output:

```text
[fuzz] Starting S1-F fuzz run: total=120,000 (corrupted_files=100,000, cli_and_text=20,000), seed=20261220, workers=8, resumed_done=0, remaining=120,000
[fuzz]   5,000/120,000 (  4.2%) | rate=362.6 cases/s | elapsed=13.8s | eta=317.1s | ok_0=778 clean_err=4,222 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  10,000/120,000 (  8.3%) | rate=482.5 cases/s | elapsed=20.7s | eta=228.0s | ok_0=1,544 clean_err=8,456 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  15,000/120,000 ( 12.5%) | rate=544.8 cases/s | elapsed=27.5s | eta=192.7s | ok_0=2,330 clean_err=12,670 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  20,000/120,000 ( 16.7%) | rate=581.8 cases/s | elapsed=34.4s | eta=171.9s | ok_0=3,113 clean_err=16,887 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  25,000/120,000 ( 20.8%) | rate=523.5 cases/s | elapsed=47.8s | eta=181.5s | ok_0=3,876 clean_err=21,124 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  30,000/120,000 ( 25.0%) | rate=549.6 cases/s | elapsed=54.6s | eta=163.7s | ok_0=4,680 clean_err=25,320 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  35,000/120,000 ( 29.2%) | rate=568.9 cases/s | elapsed=61.5s | eta=149.4s | ok_0=5,481 clean_err=29,519 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  40,000/120,000 ( 33.3%) | rate=582.5 cases/s | elapsed=68.7s | eta=137.3s | ok_0=6,261 clean_err=33,739 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  45,000/120,000 ( 37.5%) | rate=548.7 cases/s | elapsed=82.0s | eta=136.7s | ok_0=7,047 clean_err=37,953 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  50,000/120,000 ( 41.7%) | rate=561.7 cases/s | elapsed=89.0s | eta=124.6s | ok_0=7,820 clean_err=42,180 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  55,000/120,000 ( 45.8%) | rate=572.9 cases/s | elapsed=96.0s | eta=113.5s | ok_0=8,597 clean_err=46,403 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  60,000/120,000 ( 50.0%) | rate=582.3 cases/s | elapsed=103.0s | eta=103.0s | ok_0=9,363 clean_err=50,637 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  65,000/120,000 ( 54.2%) | rate=558.6 cases/s | elapsed=116.4s | eta=98.5s | ok_0=10,142 clean_err=54,858 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  70,000/120,000 ( 58.3%) | rate=567.8 cases/s | elapsed=123.3s | eta=88.1s | ok_0=10,907 clean_err=59,093 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  75,000/120,000 ( 62.5%) | rate=576.0 cases/s | elapsed=130.2s | eta=78.1s | ok_0=11,671 clean_err=63,329 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  80,000/120,000 ( 66.7%) | rate=582.3 cases/s | elapsed=137.4s | eta=68.7s | ok_0=12,455 clean_err=67,545 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  85,000/120,000 ( 70.8%) | rate=564.5 cases/s | elapsed=150.6s | eta=62.0s | ok_0=13,217 clean_err=71,783 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  90,000/120,000 ( 75.0%) | rate=571.2 cases/s | elapsed=157.6s | eta=52.5s | ok_0=13,991 clean_err=76,009 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz]  95,000/120,000 ( 79.2%) | rate=577.7 cases/s | elapsed=164.5s | eta=43.3s | ok_0=14,778 clean_err=80,222 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz] 100,000/120,000 ( 83.3%) | rate=582.2 cases/s | elapsed=171.8s | eta=34.4s | ok_0=15,562 clean_err=84,438 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz] 105,000/120,000 ( 87.5%) | rate=568.4 cases/s | elapsed=184.7s | eta=26.4s | ok_0=16,153 clean_err=88,847 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz] 110,000/120,000 ( 91.7%) | rate=573.5 cases/s | elapsed=191.8s | eta=17.4s | ok_0=16,680 clean_err=93,320 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz] 115,000/120,000 ( 95.8%) | rate=578.6 cases/s | elapsed=198.8s | eta=8.6s | ok_0=17,293 clean_err=97,707 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz] 120,000/120,000 (100.0%) | rate=583.0 cases/s | elapsed=205.8s | eta=0.0s | ok_0=17,862 clean_err=102,138 crashes=0 asan_ubsan=0 timeouts=0 bypass=0
[fuzz] SUMMARY JSON:
{
  "status": "PASS",
  "seed": 20261220,
  "target_cases": 120000,
  "target_corrupted_file_cases": 100000,
  "target_cli_and_text_cases": 20000,
  "executed_cases": 120000,
  "executed_corrupted_file_cases": 100000,
  "executed_cli_and_text_cases": 20000,
  "stopped_by_2h_cap": false,
  "workers": 8,
  "wall_seconds": 205.86,
  "cases_per_second": 582.93,
  "exit_code_0": 17862,
  "clean_error_exits": 102138,
  "crashes": 0,
  "sanitizer_reports": 0,
  "timeouts": 0,
  "validation_bypasses": 0,
  "families": {
    "cli_bad_ids": 1124,
    "cli_bad_seed": 1076,
    "cli_bad_sha256": 1106,
    "cli_bad_steps": 1106,
    "cli_bad_temp": 1081,
    "cli_bad_threads": 1042,
    "cli_bad_topp": 1095,
    "cli_conflicting_flags": 1100,
    "cli_prompt_exceeds_max_seq": 1070,
    "cli_total_fwd_exceeds_max_seq": 1106,
    "cli_valid_boundary": 1094,
    "encode_batch_corrupt": 1156,
    "encode_only_randbytes": 1173,
    "text_bad_utf8": 1106,
    "text_empty_model": 1086,
    "text_exceeds_max_seq": 1145,
    "text_valid_edge_asan": 1191,
    "text_with_v1_vocab": 1143,
    "vocab_mutation": 26664,
    "xlm_bitflip": 26668,
    "xlm_header": 25249,
    "xlm_header_vocab_sha": 1418,
    "xlm_trunc_ext": 20001
  },
  "failures": []
}
```

---

## 4. C Text Encoder Parity Counts & Encode Speed (`MB/s`)

Reproduced in one command via `.venv/bin/python -m runtime.verify_encoder --asan` (pinned Unicode version: `16.0.0`).

### 4.1 Parity Against `tokenizer/bpe.py` `Tokenizer.encode(text, allow_special=False)`

| Corpus | Description | Strings | Total Tokens | Mismatches (Release & ASan) |
|---|---|---:|---:|---:|
| **(a) T1 test fixtures** | Every string in `tokenizer/test_bpe.py` (`_build_round_trip_corpus()` + all literal test strings, including `""` and `\x00` NUL strings; also verified against 32,768-vocab) | **247** | 16,022 | **0** |
| **(b) Generated strings** | Deterministic corpus (`seed=20261220`) covering accents, `U+017F` `'ſ` contractions, Hindi/Devanagari, CJK, emoji/ZWJ, LaTeX/math, code, control/NUL bytes, and `>64`-byte whitespace & character runs | **2,000** | 180,065 | **0** |
| **(c) Real file chunks** | Read-only slices and JSONL items from `tokenizer/*` and `eval/*` | **300** | 81,559 | **0** |
| **Total** | All 3 parity corpora + end-to-end `--text` vs `--ids` generation & `--dump-logits` check | **2,547** | **277,646** | **0** |

### 4.2 C BPE Encode Throughput (`MB/s`, `1 MB = 10^6 bytes`)

Measured directly inside `xlm` (`--encode-only --vocab ... --text-file ... --bench`) across **two regimes** so piece-cache effects are completely transparent:
1. **Cold-cache unrepeated text (855,742 B, 7 fresh processes):** every source/doc/eval file and generated multilingual/code/LaTeX string appears at most once, and every run starts with a completely empty 4,096-slot `BpePieceCache`.
2. **Warm-cache 5.13 MB corpus (5,134,452 B, 5 runs):** 6× concatenation of the multi-domain corpus.

| Corpus Regime | Vocabulary | Input Bytes | Output Tokens | Median `MB/s` | Mean `MB/s` | Worst-Case (Min) `MB/s` | Median Latency |
|---|---|---:|---:|---:|---:|---:|---:|
| **Cold-cache, unrepeated** | Trained multilingual BPE (`V=2048`) | 855,742 B | 384,771 | **59.55 MB/s** | 59.49 MB/s | **58.59 MB/s** | 14.371 ms |
| **Cold-cache, unrepeated** | Full-size BPE (`V=32768`) | 855,742 B | 655,592 | **95.19 MB/s** | 96.00 MB/s | **90.37 MB/s** | 8.990 ms |
| **Warm-cache (5.13 MB)** | Trained multilingual BPE (`V=2048`) | 5,134,452 B | 2,308,626 | **59.77 MB/s** | 58.81 MB/s | **56.63 MB/s** | 85.902 ms |
| **Warm-cache (5.13 MB)** | Full-size BPE (`V=32768`) | 5,134,452 B | 3,933,552 | **103.64 MB/s** | 101.76 MB/s | **96.50 MB/s** | 49.541 ms |

---

## 5. Decode Speed Before vs. After on This Mac (Full-Size D6 110.1 M Model)

Because another Antigravity session was concurrently downloading datasets into `data/` during W2, system memory-bandwidth contention varied over wall-clock time relative to W1's idle-machine run earlier on 2026-12-20. To isolate code performance from background machine load, we measured **both**:
1. **Paired interleaved A/B benchmark** (`A, B, B, A, A, B, B, A` across 4 pairs × 20 cached decode steps = 80 steps per cell) comparing the backed-up untouched W1 binaries (`xlm_w1`, `xlm_st_w1`) head-to-head against the W2 binaries (`xlm`, `xlm_st`) at the exact same moment.
2. **Full `runtime.bench_runtime` sweeps** taken in this session immediately before any W2 edits and after all W2 edits (with W1 `REPORT.md` idle-machine numbers shown alongside for reference).

### 5.1 Paired Interleaved Head-to-Head A/B Comparison (W1 Binary vs. W2 Binary, Identical Load)

| Quant | Threads | Context Pos | W1 Mean `tok/s` (Worst) | W2 Mean `tok/s` (Worst) | Delta (W2 vs. W1) |
|---|---|---:|---:|---:|---:|
| **f32** | Single (`1T`) | **1** | 193.63 tok/s (167.84) | **195.32 tok/s** (182.28) | **+0.87%** |
| **f32** | Single (`1T`) | **256** | 185.51 tok/s (171.14) | **184.29 tok/s** (171.64) | **-0.65%** |
| **f32** | Single (`1T`) | **1000** | 160.81 tok/s (151.70) | **161.84 tok/s** (153.12) | **+0.64%** |
| **f32** | Multi (`8T`) | **1** | 240.33 tok/s (205.76) | **243.31 tok/s** (192.34) | **+1.24%** |
| **f32** | Multi (`8T`) | **256** | 228.50 tok/s (211.28) | **226.32 tok/s** (206.78) | **-0.95%** |
| **f32** | Multi (`8T`) | **1000** | 207.39 tok/s (186.08) | **208.34 tok/s** (191.17) | **+0.46%** |
| **q8** | Single (`1T`) | **1** | 146.17 tok/s (127.52) | **146.62 tok/s** (127.96) | **+0.31%** |
| **q8** | Single (`1T`) | **256** | 147.93 tok/s (135.56) | **147.32 tok/s** (98.81) | **-0.41%** |
| **q8** | Single (`1T`) | **1000** | 136.23 tok/s (127.76) | **136.24 tok/s** (129.23) | **+0.01%** |
| **q8** | Multi (`8T`) | **1** | 328.64 tok/s (231.16) | **331.37 tok/s** (292.48) | **+0.83%** |
| **q8** | Multi (`8T`) | **256** | 285.80 tok/s (246.49) | **286.27 tok/s** (253.87) | **+0.17%** |
| **q8** | Multi (`8T`) | **1000** | 254.81 tok/s (228.57) | **252.39 tok/s** (222.12) | **-0.95%** |

All 12 configurations lie within **-0.95% to +1.24%** (zero regression, well inside the 5% budget), as expected since W2 makes zero changes to the hot `forward_token()` / AArch64 NEON execution path.

### 5.2 Session Before/After `runtime.bench_runtime` Sweeps (+ W1 `REPORT.md` Idle Reference)

| Quant | Threads | Context Pos | W1 `REPORT.md` (Idle) | Pre-W2 Session Baseline | Post-W2 `bench_runtime` (Worst) | Session Delta |
|---|---|---:|---:|---:|---:|---:|
| **f32** | Single (`1T`) | **1** | 207.03 tok/s | 192.64 tok/s | **195.23 tok/s** (181.52) | **+1.34%** |
| **f32** | Single (`1T`) | **256** | 192.12 tok/s | 177.18 tok/s | **182.93 tok/s** (164.64) | **+3.25%** |
| **f32** | Single (`1T`) | **1000** | 159.32 tok/s | 157.03 tok/s | **159.14 tok/s** (146.41) | **+1.34%** |
| **f32** | Multi (`8T`) | **1** | 239.16 tok/s | 218.22 tok/s | **247.04 tok/s** (188.75) | **+13.21%** |
| **f32** | Multi (`8T`) | **256** | 215.33 tok/s | 195.39 tok/s | **226.80 tok/s** (198.81) | **+16.08%** |
| **f32** | Multi (`8T`) | **1000** | 187.75 tok/s | 171.25 tok/s | **202.09 tok/s** (142.13) | **+18.01%** |
| **q8** | Single (`1T`) | **1** | 162.10 tok/s | 156.12 tok/s | **156.93 tok/s** (147.86) | **+0.52%** |
| **q8** | Single (`1T`) | **256** | 152.53 tok/s | 149.66 tok/s | **147.74 tok/s** (98.42) | **-1.28%** |
| **q8** | Single (`1T`) | **1000** | 137.89 tok/s | 132.07 tok/s | **134.88 tok/s** (126.04) | **+2.13%** |
| **q8** | Multi (`8T`) | **1** | 336.61 tok/s | 243.93 tok/s | **322.87 tok/s** (288.27) | **+32.36%** |
| **q8** | Multi (`8T`) | **256** | 294.20 tok/s | 255.76 tok/s | **286.77 tok/s** (244.08) | **+12.12%** |
| **q8** | Multi (`8T`) | **1000** | 263.42 tok/s | 201.23 tok/s | **253.30 tok/s** (227.74) | **+25.88%** |

---

## 6. x86-64 AVX2+FMA Cross-Compile Log & `--selftest` Output (**UNVERIFIED** on x86 Hardware)

> **Status on x86-64 hardware: UNVERIFIED.**  
> `runtime/xlm_x86_avx2` cross-compiles cleanly with `-O3 -std=c11 -Wall -Wextra -Werror -target x86_64-apple-macos -mavx2 -mfma` and `objdump -d` confirms VEX-encoded `vfmadd231ps`, `vpmovsxbd`, and `vcvtdq2ps` vector loops with bounds-safe 8-byte `_mm_loadl_epi64` tails. Because this Apple Silicon host has no Rosetta runtime, x86-64 execution remains **UNVERIFIED** until `make -C runtime xlm_x86_avx2 && ./runtime/xlm_x86_avx2 --selftest` is run on an Intel or AMD machine.

Verbatim build, binary inspection, and native `--selftest` log:

```text
$ make -C runtime clean && make -C runtime all single portable asan xlm_x86_avx2
rm -rf xlm xlm_st xlm_portable xlm_asan xlm_x86_avx2 xlm.dSYM xlm_st.dSYM xlm_portable.dSYM xlm_asan.dSYM xlm_x86_avx2.dSYM
cc -O3 -std=c11 -Wall -Wextra -Werror -pthread -o xlm xlm.c -lm
cc -O3 -std=c11 -Wall -Wextra -Werror -DXLM_NO_THREADS -o xlm_st xlm.c -lm
cc -O3 -std=c11 -Wall -Wextra -Werror -DXLM_NO_SIMD -pthread -o xlm_portable xlm.c -lm
cc -O1 -g -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -pthread -o xlm_asan xlm.c -lm
cc -O3 -std=c11 -Wall -Wextra -Werror -target x86_64-apple-macos -mavx2 -mfma -pthread -o xlm_x86_avx2 xlm.c -lm

$ file runtime/xlm runtime/xlm_x86_avx2
runtime/xlm:          Mach-O 64-bit executable arm64
runtime/xlm_x86_avx2: Mach-O 64-bit executable x86_64

$ ./runtime/xlm --selftest
SELFTEST backend=neon shapes=8 f32_max_diff=2.861e-06 q8_max_diff=8.106e-06 PASS

$ ./runtime/xlm_portable --selftest
SELFTEST backend=portable shapes=8 f32_max_diff=0.000e+00 q8_max_diff=0.000e+00 PASS

$ ./runtime/xlm_asan --selftest
SELFTEST backend=neon shapes=8 f32_max_diff=2.861e-06 q8_max_diff=7.629e-06 PASS
```

---

## 7. Contract Deviations & Notes for Verification

- **Deviations from Contract W2:** **None.** Every frozen interface, header limit, SHA-256 check, vocab rule, fuzz target, Unicode/BPE parity corpus, x86-64 AVX2 cross-compile rule, and fast-test budget (`5.64 s <= 75 s`) was met literally.
- **Additive, backward-compatible engineering details (logged in `runtime/DECISIONS.md` `W2-D1..W2-D6`):**
  1. **`.vocab` v2 with v1 fallback (`W2-D2`):** BPE merges are stored in `.vocab` `XLV1` `version = 2` (chosen from the contract's two permitted options and authenticated by `vocab_sha256`), while `xlm` continues accepting `version = 1` `.vocab` files for `--ids` output decoding.
  2. **NUL-safe & standalone encoder flags (`W2-D3`):** Alongside `--text "<string>"`, `xlm` adds `--text-file <path>`, `--encode-only`, and `--encode-batch <path>` so T1 fixture strings containing embedded `\x00` bytes (which POSIX `execve` NUL-terminated `argv` cannot pass) and empty strings (`""`) are tested directly against the C encoder.
  3. **100k file + 20k CLI fuzz split (`W2-D6`):** `runtime/fuzz.py` defaults to `--file-cases 100000 --cli-cases 20000` (120,000 total ASan/UBSan cases) so CLI/`--text` fuzzing is additive and never subsamples the 100,000 corrupted `.xlm`/`.vocab` file count.
  4. **Housekeeping note for root `.gitignore`:** Because editing files outside `runtime/` is off-limits under Contract W2, `runtime/xlm_x86_avx2` (`+.dSYM`) should be added alongside `runtime/xlm*` when root `.gitignore` is initialized (`S1-D`).
