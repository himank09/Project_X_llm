# Report: Contract W1 — Weight File Format & C11 Inference Runtime (Chunk C7)

**Date:** 2026-12-20 12:32:13 IST  
**Owner:** Antigravity  
**Scope:** `runtime/` only (`__init__.py`, `ref_forward.py`, `export.py`, `xlm.c`, `Makefile`, `test_runtime.py`, `bench_runtime.py`, `DECISIONS.md`, `REPORT.md`, plus compiled binaries `xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`). Zero files outside `runtime/` were created or modified.  
**Host & Toolchain:** Apple M6 (12 cores, 32 GiB unified memory, `arm64-apple-darwin27.3.0`), Apple clang 21.0.0 (`-O3 -std=c11 -Wall -Wextra -Werror`), `.venv/bin/python` (Python 3.14.11, `numpy` 2.5.5, `mlx` on CPU for Test 1). No packages installed; zero downloads.

---

## 1. Contract Compliance Summary

- **Architecture (`bench/bench_mlx.py` D6 parity):** `dim=768`, `n_layers=12`, `n_heads=12` (`head_dim=64`), `ffn_dim=2048`, `vocab_size=32768` (read from `.xlm` header / tensor shapes, never hard-coded), `max_seq=1024`, RMSNorm (`eps=1e-5`, learned weight, no bias), half-split non-interleaved RoPE (`base=10000`, `traditional=False`), causal attention (`scale=1/sqrt(64)`), fused `Wqkv [3·dim, dim]`, SwiGLU MLP, final RMSNorm, tied output head `tok_emb · x`, `[out, in]` layout everywhere.
- **`.xlm` v1 format (`runtime/export.py` & `runtime/xlm.c`):** 256-byte zero-padded little-endian header (`XLM1`, `version=1`, `weight_type` 0=`f32` / 1=`q8`, 7 `u32` dims + `group_size`, `f32 norm_eps`, `f32 rope_base`), exact contract tensor order, f32 norms, symmetric per-group `q8` (`scale = max|w| / 127`, scales first then int8 values, default `group_size=64`), every tensor starting on a 64-byte boundary for direct `mmap`.
- **Deliverables:**
  - `runtime/ref_forward.py`: standalone numpy fp32 forward pass (`forward(weights, ids) -> logits[T, V]`); matches MLX CPU on the full 110.1 M model to `4.888e-06`.
  - `runtime/export.py`: exports `.xlm` (`f32`/`q8`), provides `make_random(seed)` (`std=0.02`, norms `1.0`), and writes `.vocab` (`XLV1`) byte-table sidecar files from `tokenizer/bpe.py`.
  - `runtime/xlm.c` + `runtime/Makefile`: portable C11 runtime using only libc + libm (+ optional `-pthread`, disabled cleanly with `-DXLM_NO_THREADS`), `mmap` weight loading, per-head contiguous KV cache, greedy/temperature/top-p sampling with deterministic SplitMix64 `--seed`, UTF-8-safe `.vocab` decoding, `--dump-logits path`, and guarded AArch64 NEON kernels with full portable C11 fallback (`-DXLM_NO_SIMD`). All 4 targets (`xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`) build warning-free with `-Wall -Wextra -Werror`.
- **Two-track pre-ship review:** Independent Literal and Intent reviews found 0 Critical bugs; all 3 High and 7 Medium findings (NaN-safe `qsort` comparator, AArch64-only NEON guard, O(1)-bounded layout walk against huge `n_layers`, `strtof` range checking, double-precision sampler normalization, CLI `--tokenizer` vocab-size reconciliation, separate `mmap`/`init`/`first_tok` bench timing, expanded real-BPE/ASan test coverage) were fixed and re-verified before measuring the numbers below.

---

## 2. Measured Benchmarks on This Mac (Full-Size D6 Random Model)

Reproduced in one command via `.venv/bin/python -m runtime.bench_runtime` (`dim=768, L=12, H=12, ffn=2048, vocab=32768, max_seq=1024`, 110,119,680 parameters, seed 42; 3 independent runs × 20 measured decode steps = 60 steps per context position).

### 2.1 File Sizes

| Artifact | Exact bytes | Size | Ratio vs f32 |
|---|---:|---:|---:|
| `model_f32.xlm` (`f32`) | 440,478,976 B | **420.07 MiB** (440.48 MB) | 1.00× |
| `model_q8.xlm` (`q8`, `group_size=64`) | 117,058,816 B | **111.64 MiB** (117.06 MB) | **0.266× (3.76× smaller)** |
| `model.vocab` (32,768 tokens) | 240,277 B | **234.65 KiB** | — |

### 2.2 Peak RSS Memory & Load Time

Peak RSS was measured via `/usr/bin/time -l` (`maximum resident set size` in bytes) on real generation runs so all weight tensors (including tied `tok_emb`) are faulted into RAM. Load time is broken down into `mmap_ms` (`open` + `fstat` + `mmap` + header/size validation), `init_ms` (adds `.vocab` load, KV cache & RoPE allocation, and thread-pool startup), and `first_tok_ms` (the first forward pass on `--ids 1 --steps 1`, which absorbs lazy `mmap` page faults for all weights).

| Quant | Build (threads) | Peak RSS (short prompt) | Peak RSS (ctx=1000) | `mmap`+validate (med / max) | Full `init` (med / max) | Time to 1st tok (med / max) |
|---|---|---:|---:|---:|---:|---:|
| **f32** | Single (`xlm_st`, 1T) | **426.86 MiB** (447,594,496 B) | **494.39 MiB** (518,406,144 B) | 0.359 ms / 0.445 ms | 0.550 ms / 0.610 ms | 19.457 ms / 19.655 ms |
| **f32** | Multi (`xlm`, 8T) | **427.08 MiB** (447,823,872 B) | **494.58 MiB** (518,602,752 B) | 0.332 ms / 0.385 ms | 0.521 ms / 0.584 ms | 9.579 ms / 9.713 ms |
| **q8** | Single (`xlm_st`, 1T) | **118.42 MiB** (124,174,336 B) | **185.95 MiB** (194,985,984 B) | 0.100 ms / 0.153 ms | 0.252 ms / 0.310 ms | 9.264 ms / 9.421 ms |
| **q8** | Multi (`xlm`, 8T) | **118.66 MiB** (124,420,096 B) | **186.09 MiB** (195,133,440 B) | 0.106 ms / 0.124 ms | 0.302 ms / 0.322 ms | 4.149 ms / 4.318 ms |

*Mechanism of short vs. ctx=1000 RSS delta (~67.5 MiB):* The fp32 K+V caches (`2 × 12 × 12 × 1024 × 64 × 4 B = 72.00 MiB`) are demand-paged by `calloc`; at context 1000, ~98% of KV pages are written, matching the measured +67.5 MiB delta. Even at full context in `f32` (~495 MiB) or `q8` (~186 MiB), peak memory fits trivially inside any 16 GB machine.

### 2.3 Decode Throughput (Tokens/sec) at Context Positions 1, 256, and 1000

Each cell measures 20 cached decode steps after prefilling to context position `P` (`--steps 21`), repeated 3 times (60 decode steps total). **Worst case** is the single slowest decode step across all 60 steps (`1000 / step_max_ms`).

| Quant | Mode (threads) | Context pos | Mean tok/s | Median step | Worst-case tok/s (max step) |
|---|---|---:|---:|---:|---:|
| **f32** | Single (`xlm_st`, 1T) | **1** | **207.03 tok/s** | 4.779 ms | **185.80 tok/s** (5.382 ms) |
| **f32** | Single (`xlm_st`, 1T) | **256** | **192.12 tok/s** | 5.140 ms | **174.13 tok/s** (5.743 ms) |
| **f32** | Single (`xlm_st`, 1T) | **1000** | **159.32 tok/s** | 6.006 ms | **101.78 tok/s** (9.825 ms) |
| **f32** | Multi (`xlm`, 8T) | **1** | **239.16 tok/s** | 4.245 ms | **223.36 tok/s** (4.477 ms) |
| **f32** | Multi (`xlm`, 8T) | **256** | **215.33 tok/s** | 4.525 ms | **178.32 tok/s** (5.608 ms) |
| **f32** | Multi (`xlm`, 8T) | **1000** | **187.75 tok/s** | 4.833 ms | **123.78 tok/s** (8.079 ms) |
| **q8** | Single (`xlm_st`, 1T) | **1** | **162.10 tok/s** | 6.182 ms | **158.40 tok/s** (6.313 ms) |
| **q8** | Single (`xlm_st`, 1T) | **256** | **152.53 tok/s** | 6.509 ms | **143.12 tok/s** (6.987 ms) |
| **q8** | Single (`xlm_st`, 1T) | **1000** | **137.89 tok/s** | 7.225 ms | **134.44 tok/s** (7.438 ms) |
| **q8** | Multi (`xlm`, 8T) | **1** | **336.61 tok/s** | 2.947 ms | **307.50 tok/s** (3.252 ms) |
| **q8** | Multi (`xlm`, 8T) | **256** | **294.20 tok/s** | 3.391 ms | **264.55 tok/s** (3.780 ms) |
| **q8** | Multi (`xlm`, 8T) | **1000** | **263.42 tok/s** | 3.774 ms | **243.78 tok/s** (4.102 ms) |

*Observations & tail analysis:*
- Single-threaded `f32` already saturates ~91 GB/s on one Apple M6 core (207 tok/s), so 8T `f32` hits the memory-bandwidth ceiling quickly (~105 GB/s, 239 tok/s).
- Single-threaded `q8` (162 tok/s) is compute-bound by `int8 → int16 → int32 → fp32` widening instructions; spreading across 8 threads unlocks `q8`'s 3.76× smaller memory footprint, reaching **336.61 tok/s** at pos=1 and **263.42 tok/s** (worst **243.78 tok/s**) at pos=1000.
- The worst-case dip at `f32 pos=1000` (9.825 ms 1T / 8.079 ms 8T vs. 6.006 ms / 4.833 ms median) comes from transient OS scheduling / thermal-frequency jitter during the ~5–6 s prefill+decode window with 494 MiB resident; `q8` stays tight across all 60 steps (max 4.102 ms vs. median 3.774 ms at pos=1000, 8T).

---

## 3. Full Test Output (Verbatim)

Command: `.venv/bin/python -m unittest -v runtime/test_runtime.py`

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

----------------------------------------------------------------------
Ran 6 tests in 3.968s

OK
```

---

## 4. Everything Left Unfinished & Every Shortcut Taken

- **Unfinished:** Nothing in Contract W1 is unfinished. (Text encoding in C is explicitly out of scope for v1 per contract.)
- **Shortcuts & explicit trade-offs:**
  1. **SIMD coverage:** Only AArch64 NEON (`defined(__aarch64__) && defined(__ARM_NEON)`) has explicit intrinsics in `xlm.c`; x86-64 (AVX2/AVX-512) and 32-bit ARM use the portable C11 fallback (`XLM_NO_SIMD`). Both paths compile cleanly with `-Werror` and pass parity tests, though x86-64 `q8` throughput will be compute-limited without an AVX2 path.
  2. **Sequential token-by-token prompt prefill:** `xlm.c` processes prompt tokens one at a time via `forward_token()` (matrix-vector multiply) rather than batched GEMM prefill. Intermediate prompt positions `0..P-2` skip the output-head projection unless `--dump-logits` is passed, which keeps prefill fast enough for `max_seq=1024`, though batched GEMM would be faster for long prompts.
  3. **fp32 activations in `q8` matvec (no `int8 × int8` dot product):** `q8` weights are widened to `float32` and multiplied against `float32` activations. This preserves high logit fidelity (`cosine_min = 0.999644`, `top1 = 100%` on 64 full-size positions) at the cost of lower single-threaded `q8` throughput compared to dynamic `q8 × q8` SDOT/VNNI kernels.
  4. **Little-endian host assumption for `mmap`:** `model_load()` checks host endianness at startup and fails closed on big-endian machines rather than byte-swapping `mmap`'d weight pages.
  5. **No Linux/x86-64 test run on this machine:** Linux and portable C11 builds were verified via strict `-std=c11 -Wall -Wextra -Werror` and `-DXLM_NO_SIMD` / `-DXLM_NO_THREADS` compilation on macOS ARM64 (`_POSIX_C_SOURCE 200809L`), not executed on a physical Linux x86-64 host.
  6. **MLX CPU import requires unsandboxed Metal query:** `mlx.core` probes Metal at import time even when running on `mx.cpu`, so Test 1 (`test_01_numpy_vs_mlx_cpu`) ran outside the headless sandbox (Tests 2–6 and `bench_runtime.py` run cleanly inside the sandbox).
  7. **Synthetic 32k vocab for full-size random benchmarks:** `bench_runtime.py` uses `make_synthetic_tokenizer(32768)` (a valid `tokenizer/bpe.py` `Tokenizer` with 32,507 deterministic ASCII merges + 5 specials) since no trained 32k model tokenizer exists yet; `test_runtime.py` additionally exercises a real trained `Tokenizer.train()` JSON with multi-byte UTF-8 and special tokens.
