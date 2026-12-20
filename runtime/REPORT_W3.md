# Report: Contract W3 — int4 (`q4`) Weights for the C Runtime (`runtime/`)

**Date:** 2026-12-20 21:55:05 IST  
**Owner:** Antigravity  
**Contract:** `contracts/W3_runtime_int4.md` (finishes chunk C7, building on Contracts W1 & W2)  
**Scope:** Strictly `runtime/` only (`FORMAT.md`, `export.py`, `simd_kernels.h`, `xlm.c`, `test_runtime.py`, `fuzz.py`, `bench_runtime.py`, `DECISIONS.md` `W3-D1..W3-D6`, `REPORT_W3.md`, baseline backup `xlm_preW3`, and compiled binaries `xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`, `xlm_x86_avx2`). Zero files outside `runtime/` were written; zero new dependencies, downloads, or network calls.  
**Host & Toolchain:** Apple M6 (`arm64-apple-darwin27.3.0`), Apple clang 21.0.0 (`-O3 -std=c11 -Wall -Wextra -Werror`), `.venv/bin/python` (Python 3.14.11).

---

## 1. What Was Built

1. **Format Specification (`runtime/FORMAT.md`):**
   - Documented `q4` (`weight_type == 2`) directly alongside `q8` in the existing 256-byte header layout (no new header fields).
   - Fixed wire layout: even `group_size` in `2..4096` dividing both `dim` and `ffn_dim`; 64-byte-aligned tensor starts; per-tensor `scales` (`rows * (cols / group_size)` little-endian `float32`, `scale = max(|group|) / 7.0`, `0.0` for zero groups) immediately followed by `rows * (cols / 2)` packed `uint8` bytes (`q = clamp(round(w / scale), -7, 7)`, stored as `q + 8` in `1..15`, low nibble = even column, high nibble = odd column); code `0` (`-8`) forbidden; norm vectors remain `f32`.
2. **Exporter & On-Disk Reference Loader (`runtime/export.py`):**
   - Preserved `export_xlm(...)`'s exact existing positional and keyword arguments (`quant`, `group_size`, `config`, `*, vocab_sha256`) and added keyword-only `weight_type` (`"f32"`, `"q8"`, `"q4"`, also accepted via `quant="q4"`), rejecting conflicting arguments symmetrically and non-`int` `group_size` values cleanly (`W3-D1`, `W3-D6`).
   - Added `quantize_q4()`, `dequantize_q4()`, and `load_xlm_as_f32()` so the Python reference parses and dequantizes the actual on-disk `.xlm` `q4` file (rejecting any code `0` nibble) before running unmodified `runtime/ref_forward.py`.
3. **C Loader, SWAR Validator, and Kernels (`runtime/xlm.c`, `runtime/simd_kernels.h`):**
   - Enforces `weight_type == 2`, even `group_size` in `2..4096` dividing `dim` and `ffn_dim`, all W2 S1-E limits, `--sha256` (pre-mmap + mapped re-check), explicit-only `--vocab` + `vocab_sha256` binding, and overflow-checked exact file size **before** `mmap()` or `calloc()`.
   - Scans all packed `q4` matrix payloads (`tok_emb`, `wqkv`, `wo`, `w1`, `w3`, `w2`) at load time via an alignment-safe (`memcpy`) 64-bit SWAR zero-nibble check + `<8`-byte scalar tail, rejecting any file containing code `0` (`-8`) before `runstate_init()` (`W3-D2`).
   - Implemented `q4` matvec, fused `w1`/`w3` SwiGLU (`swiglu_q4_range`), and `embed_lookup` across:
     - **Portable C11** (`xlm_portable`, always compiled, threaded like `q8`).
     - **AArch64 NEON** (`xlm`, `xlm_st`, `xlm_asan`): pre-deinterleaves `x` once per `matvec_range` / `swiglu_q4_range` (`group_size % 32 == 0`, `cols <= 4096`) into sequential `xe`/`xo` stack buffers and computes signed 16-byte `vsubq_s8(..., 8)` in identical 32-column order across 2-row and 1-row paths, guaranteeing 100% cross-thread bit-for-bit determinism (`W3-D3`, `W3-D5`, `W3-D6`).
     - **Opt-in x86-64 AVX2+FMA** (`xlm_x86_avx2` only): alignment-safe `memcpy` + `_mm_cvtsi64_si128` / `_mm_cvtsi32_si128`, `_mm_unpacklo_epi8` nibble interleaving, `_mm_sub_epi8(..., 8)`, `_mm256_cvtepi8_epi32 -> _mm256_cvtepi32_ps -> _mm256_fmadd_ps`, behind `--selftest`. **Status: UNVERIFIED** at runtime on this ARM64 host until `./xlm_x86_avx2 --selftest` runs on x86-64 hardware.
   - Left all `f32` and `q8` hot loops unchanged; saved pre-W3 binary as `runtime/xlm_preW3` and verified byte-identical `f32`/`q8` behavior.
4. **Tests, Fuzzer, and Interleaved Benchmarks (`runtime/test_runtime.py`, `runtime/fuzz.py`, `runtime/bench_runtime.py`):**
   - Added `test_12` (frozen `f32`/`q8` vs `xlm_preW3` and `export_xlm` byte identity), `test_13` (`q4` correctness across 5 models / 3 shapes / 4 group sizes / 3 prompts each + raw wire-byte golden check + `--threads 3 == ST` bit-exact check + KV cache), and `test_14` (`q4` header/group_size/code-0 SWAR+tail+layer/W2 protections under ASan/UBSan).
   - Extended `runtime/fuzz.py` with `--q4-cases` covering 5 dedicated `q4` mutation families across `group_size=32` (NEON fast path) and `group_size=8` (scalar tail + unrecorded hash).
   - Extended `runtime/bench_runtime.py` with `--baseline`, mirrored interleaved rounds, `q4` size/RSS/decode timing, and `--w3-verify`.

---

## 2. Build & `--selftest` Verification

Command:
```bash
make -B -C runtime all single portable asan x86_avx2 && ./runtime/xlm --selftest && ./runtime/xlm_st --selftest && ./runtime/xlm_portable --selftest && ./runtime/xlm_asan --selftest && file runtime/xlm_x86_avx2
```

Verbatim output:
```text
cc -O3 -std=c11 -Wall -Wextra -Werror -pthread -o xlm xlm.c -lm
cc -O3 -std=c11 -Wall -Wextra -Werror -DXLM_NO_THREADS -o xlm_st xlm.c -lm
cc -O3 -std=c11 -Wall -Wextra -Werror -DXLM_NO_SIMD -pthread -o xlm_portable xlm.c -lm
cc -O1 -g -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer -pthread -o xlm_asan xlm.c -lm
cc -O3 -std=c11 -Wall -Wextra -Werror -target x86_64-apple-macos -mavx2 -mfma -pthread -o xlm_x86_avx2 xlm.c -lm
SELFTEST backend=neon shapes=13 f32_max_diff=9.537e-06 q8_max_diff=3.052e-05 q4_max_diff=3.815e-05 PASS
SELFTEST backend=neon shapes=13 f32_max_diff=9.537e-06 q8_max_diff=3.052e-05 q4_max_diff=3.815e-05 PASS
SELFTEST backend=portable shapes=13 f32_max_diff=0.000e+00 q8_max_diff=0.000e+00 q4_max_diff=0.000e+00 PASS
SELFTEST backend=neon shapes=13 f32_max_diff=9.537e-06 q8_max_diff=3.052e-05 q4_max_diff=3.815e-05 PASS
runtime/xlm_x86_avx2: Mach-O 64-bit executable x86_64
```

> **AVX2 Status:** `runtime/xlm_x86_avx2` cross-compiles cleanly with `-Wall -Wextra -Werror` and includes full `f32`/`q8`/`q4` `--selftest` coverage (`matvec_range`, `dot_q4_row`, `swiglu_q4_range`), but remains **UNVERIFIED** at runtime until `./runtime/xlm_x86_avx2 --selftest` is executed on x86-64 hardware.

---

## 3. Correctness: C `q4` vs. Python On-Disk Dequantize + `ref_forward.py`

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m runtime.bench_runtime --baseline runtime/xlm_preW3 --rounds 6 --skip-rss --w3-verify
```

All 3 random models (2 shapes: full D6 `768×12` and compact `128×3`; 2 group sizes: `64` and `32`) × 3 prompts (lengths `1`, `17`, `64`) match `load_xlm_as_f32` + `runtime/ref_forward.py` to `<= 4.89e-06` (20× below the `1e-4` gate):

| Model (Shape, Seed, Group Size) | Prompt Length | NEON `xlm` Max Abs Diff | Portable `xlm_portable` Max Abs Diff | Gate (`<= 1e-4`) |
|---|---:|---:|---:|:---:|
| Full D6 (`dim=768, L=12, ffn=2048, V=32768`, `seed=42`, `gs=64`) | 1 | `1.200e-06` | `1.431e-06` | PASS |
| Full D6 (`dim=768, L=12, ffn=2048, V=32768`, `seed=42`, `gs=64`) | 17 | `4.530e-06` | `4.828e-06` | PASS |
| Full D6 (`dim=768, L=12, ffn=2048, V=32768`, `seed=42`, `gs=64`) | 64 | `4.888e-06` | `4.411e-06` | PASS |
| Compact (`dim=128, L=3, ffn=256, V=320`, `seed=101`, `gs=32`) | 1 | `1.490e-07` | `1.788e-07` | PASS |
| Compact (`dim=128, L=3, ffn=256, V=320`, `seed=101`, `gs=32`) | 17 | `4.768e-07` | `5.662e-07` | PASS |
| Compact (`dim=128, L=3, ffn=256, V=320`, `seed=101`, `gs=32`) | 64 | `5.364e-07` | `5.960e-07` | PASS |
| Compact (`dim=128, L=3, ffn=256, V=320`, `seed=202`, `gs=64`) | 1 | `1.788e-07` | `1.863e-07` | PASS |
| Compact (`dim=128, L=3, ffn=256, V=320`, `seed=202`, `gs=64`) | 17 | `4.172e-07` | `4.172e-07` | PASS |
| Compact (`dim=128, L=3, ffn=256, V=320`, `seed=202`, `gs=64`) | 64 | `4.768e-07` | `5.960e-07` | PASS |

Additional parity verified in `test_13` (`runtime/test_runtime.py`): `gs=16` (`128×3`), `gs=6` with explicit all-zero groups (`24×2`), raw on-disk byte golden check (`[-7,+7] -> 0xF1`, `[0,0] -> 0x88`, 64-byte-aligned `f32` norms), `--threads 3` vs `xlm_st` (`1T`) bit-exact (`np.array_equal`), and KV-cache incremental generation vs full recompute (`0.000e+00` vs fresh C, `3.576e-07` vs `ref_forward.py`).

---

## 4. Quality Report (Randomly Initialized Full D6 Model, `seed=42`, Same 3 Prompts)

Reported (not gated; random weights cannot measure real language-modeling quality). Produced by the same `--w3-verify` command above:

| Quantization vs. `f32` | Prompt Len | Mean Abs Logit Error | Max Abs Logit Error | Cosine Sim | Top-1 Agreement |
|---|---:|---:|---:|---:|---:|
| **`q8` (`gs=64`) vs. `f32`** | 1 | `0.009508` | `0.049199` | `0.999770` | `1/1` (100.00%) |
| **`q8` (`gs=64`) vs. `f32`** | 17 | `0.011515` | `0.075505` | `0.999661` | `17/17` (100.00%) |
| **`q8` (`gs=64`) vs. `f32`** | 64 | `0.012938` | `0.094029` | `0.999565` | `56/64` (87.50%) |
| **`q8` (`gs=64`) aggregate (82 pos)** | **82** | **`0.012601`** | **`0.094029`** | **`0.999588`** | **`74/82` (90.24%)** |
| **`q4` (`gs=64`) vs. `f32`** | 1 | `0.174833` | `0.862168` | `0.922583` | `1/1` (100.00%) |
| **`q4` (`gs=64`) vs. `f32`** | 17 | `0.189385` | `1.141294` | `0.909083` | `3/17` (17.65%) |
| **`q4` (`gs=64`) vs. `f32`** | 64 | `0.192286` | `1.255551` | `0.905058` | `18/64` (28.12%) |
| **`q4` (`gs=64`) aggregate (82 pos)** | **82** | **`0.191472`** | **`1.255551`** | **`0.906113`** | **`22/82` (26.83%)** |
| **`q4` (`gs=32`) vs. `f32`** | 1 | `0.173809` | `0.926316` | `0.923559` | `1/1` (100.00%) |
| **`q4` (`gs=32`) vs. `f32`** | 17 | `0.170457` | `1.023484` | `0.926424` | `4/17` (23.53%) |
| **`q4` (`gs=32`) vs. `f32`** | 64 | `0.186001` | `1.191522` | `0.911638` | `8/64` (12.50%) |
| **`q4` (`gs=32`) aggregate (82 pos)** | **82** | **`0.182630`** | **`1.191522`** | **`0.914867`** | **`13/82` (15.85%)** |

---

## 5. Size, Memory, and Interleaved Decode Speed (Full D6 110.1 M Model)

### 5.1 File Size, Load Latency, and Peak RSS

File size & RSS command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m runtime.bench_runtime --baseline runtime/xlm_preW3 --rounds 4 --w3-verify
```

| Artifact / Weight Type | File Size (Bytes) | File Size (MiB) | Ratio vs. `f32` | `mmap_ms` Med (8T) | `first_tok_ms` Med (8T) | Peak RSS Short (8T) | Peak RSS `ctx=1000` (8T) |
|---|---:|---:|---:|---:|---:|---:|---:|
| **`f32`** | 440,478,976 | **420.07 MiB** | 1.00× | 0.495 ms | 11.675 ms | 427.89 MiB | 495.33 MiB |
| **`q8` (`gs=64`)** | 117,058,816 | **111.64 MiB** | 3.76× smaller | 0.100 ms | 3.965 ms | 119.42 MiB | 186.89 MiB |
| **`q4` (`gs=64`)** | 62,008,576 | **59.14 MiB** | **7.10× smaller** | 4.184 ms | 3.339 ms | **66.97 MiB** | **134.48 MiB** |
| **`q4` (`gs=32`)** | 68,889,856 | **65.70 MiB** | 6.39× smaller | — | — | — | — |
| **`.vocab` v2 (`V=32768`)** | 500,337 | 0.48 MiB (488.61 KiB) | — | — | — | — | — |

*(Note: `q4` `mmap_ms` includes the 52.5 MiB upfront SWAR code-0 payload scan, which also faults pages in ahead of time and reduces `first_tok_ms` below both `f32` and `q8`.)*

### 5.2 Interleaved Decode Throughput (`1T` and `8T`, Positions `1 / 256 / 1000`)

Command (6 mirrored interleaved rounds × 20 cached decode steps = **120 cached decode steps per cell**):
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m runtime.bench_runtime --baseline runtime/xlm_preW3 --rounds 6 --skip-rss --w3-verify
```

| Threads | Context Pos | `preW3 f32` Mean (Worst) | `new f32` Mean (Worst) | `f32` Delta | `preW3 q8` Mean (Worst) | `new q8` Mean (Worst) | `q8` Delta | **`new q4 (gs=64)` Mean (Worst)** | `q4` vs `f32` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **1T** | **1** | 194.25 (168.72) | 194.56 (164.50) | **+0.16%** | 159.94 (149.66) | 160.69 (149.90) | **+0.47%** | **141.80 (135.57)** | -27.1% |
| **1T** | **256** | 180.52 (160.05) | 177.00 (150.24) | **-1.95%** | 148.14 (74.27) | 149.75 (139.35) | **+1.09%** | **134.59 (122.87)** | -24.0% |
| **1T** | **1000** | 150.20 (132.93) | 152.35 (136.93) | **+1.43%** | 130.47 (114.44) | 129.62 (114.00) | **-0.65%** | **120.63 (111.89)** | -20.8% |
| **8T** | **1** | 227.89 (199.48) | 229.40 (199.20) | **+0.66%** | 313.43 (265.11) | 302.83 (125.11)* | **-3.38%** | **288.92 (260.15)** | **+25.9%** |
| **8T** | **256** | 209.27 (142.29) | 208.41 (154.27) | **-0.41%** | 262.62 (222.97) | 263.95 (223.11) | **+0.51%** | **246.10 (216.40)** | **+18.1%** |
| **8T** | **1000** | 183.72 (138.37) | 180.19 (129.38) | **-1.92%** | 242.65 (181.62) | 248.72 (205.85) | **+2.50%** | **235.96 (206.48)** | **+30.9%** |

*\*At `8T pos=1`, `new q8` median matched `preW3 q8` exactly (`313.79` vs `313.81 tok/s`, `-0.01%`), with one single-step OS preemption outlier (`7.993 ms`) pulling the 6-round mean to `-3.38%`. All 12 `f32` and `q8` cells lie within `-3.38%` to `+2.50%`, satisfying the `<= 5%` no-regression gate across every cell.*

---

## 6. Security: ASan/UBSan Mutation Fuzzing (50,000 `q4` + 1,200 `f32`/`q8`/CLI Regression)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m runtime.fuzz --file-cases 1000 --cli-cases 200 --q4-cases 50000 --seed 20261221 --workers 8 --batch-size 500 --checkpoint <scratch>/w3_fuzz_final.ckpt.jsonl
```

- **Dedicated `q4` cases executed:** **50,000** (`q4_code0_injection`: 12,500; `q4_header`: 11,851; `q4_header_vocab_sha`: 649; `q4_trunc_ext`: 10,000; `q4_nan_scales`: 5,000; `q4_bitflip`: 5,000; `q4_bad_sha256`: 1,030; `q4_cli_bounds`: 1,020; `q4_bad_vocab`: 979; `q4_bad_text_utf8`: 968; `q4_valid_text`: 526; `q4_valid_boundary`: 477)
- **Existing `f32`/`q8`/CLI regression cases executed:** **1,200** (`1,000` corrupted f32/q8 `.xlm` & `.vocab` file cases + `200` CLI/`--text`/`--encode-batch` cases)
- **Total executed under `xlm_asan` (`-fsanitize=address,undefined`, `abort_on_error=1`):** **51,200 cases** in **92.13 s** (**555.75 cases/s**, 8 workers)
- **Result:** **PASS — 0 crashes, 0 AddressSanitizer/UndefinedBehaviorSanitizer reports, 0 timeouts, 0 validation bypasses** (`7,233` exit code `0`, `43,967` clean error exits)

Verbatim summary JSON:
```json
{
  "status": "PASS",
  "seed": 20261221,
  "target_cases": 51200,
  "target_corrupted_file_cases": 1000,
  "target_cli_and_text_cases": 200,
  "target_q4_cases": 50000,
  "executed_cases": 51200,
  "executed_corrupted_file_cases": 1000,
  "executed_cli_and_text_cases": 200,
  "executed_q4_cases": 50000,
  "stopped_by_2h_cap": false,
  "workers": 8,
  "wall_seconds": 92.13,
  "cases_per_second": 555.75,
  "exit_code_0": 7233,
  "clean_error_exits": 43967,
  "crashes": 0,
  "sanitizer_reports": 0,
  "timeouts": 0,
  "validation_bypasses": 0,
  "failures": []
}
```

---

## 7. Test Suite Verification

### 7.1 Runtime Test Suite (`runtime/test_runtime.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 XLM_REQUIRE_PREW3=1 .venv/bin/python -B -m unittest -v runtime/test_runtime.py
```

Result: **14/14 tests OK in 7.084 s** (well within the 75 s limit):
```text
test_01_numpy_vs_mlx_cpu ... [Test 1] full-size numpy vs MLX CPU max abs diff: 4.888e-06 ... ok
test_02_c_vs_numpy_f32_three_lengths ... [Test 2] full-size len=1/17/200 max abs diff: 1.609e-06 / 5.245e-06 / 5.484e-06 ... ok
test_03_kv_cache_matches_full_recompute ... [Test 3] f32 vs numpy=5.066e-07, f32 vs fresh-C=0.000e+00, q8 vs fresh-C=0.000e+00 ... ok
test_04_q8_vs_f32_accuracy ... [Test 4] max_abs_diff=6.4562e-02, cosine_flat=0.999694, top1_agreement=100.00% ... ok
test_05_determinism_and_greedy_argmax ... [Test 5] deterministic + greedy (10/10) + real BPE decode verified ... ok
test_06_malformed_files_and_asan_ubsan ... [Test 6] release and ASan/UBSan clean ... ok
test_07_w2_header_limits_off_by_one_asan ... [Test 7] 25 header boundary cases + 4 CLI caps verified ... ok
test_08_w2_sha256_flag ... [Test 8] --sha256 match/off-by-1/malformed verified ... ok
test_09_w2_vocab_hashing_and_no_autodiscovery ... [Test 9] no auto-discovery, vocab_sha256, frozen stdout verified ... ok
test_10_w2_c_text_encoder_parity_500 ... [Test 10] 500/500 strings (0 mismatches) + --text == --ids ... ok
test_11_w2_selftest_and_x86_cross_build ... [Test 11] --selftest PASS on all 4 native builds; xlm_x86_avx2 built ... ok
test_12_w3_frozen_f32_q8_vs_preW3 ... [Test 12] Frozen export_xlm and f32/q8 stdout, --dump-logits, and exit codes byte-identical to xlm_preW3 ... ok
test_13_w3_q4_correctness_models_prompts_and_kv ... [Test 13] q4 parity PASS across 5 models (3 shapes, gs=64/32/16/6, 3 prompts each, golden wire-bytes, 3T==1T bit-exact): max_diff=4.888e-06, KV diff vs C=0.000e+00, vs ref=3.576e-07 ... ok
test_14_w3_q4_validation_code0_and_w2_protections_asan ... [Test 14] q4 header/group_size (15), code-0 SWAR+tail+layer (6), --sha256, vocab_sha256, no-autodiscovery, --text, and NaN-scale verified under ASan/UBSan ... ok

Ran 14 tests in 7.084s — OK
```

### 7.2 Unmodified Model Acceptance Gate (`model/test_model.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest model/test_model.py
```

Result: **3/3 tests OK in 0.623 s** (`MLX vs ref_forward max abs diff: 2.38e-07`, `MLX vs C runtime max abs diff: 7.15e-07`, `loss 6.250 -> 0.489`).

---

## 8. Deviations and Open Notes

- **Contract deviations:** None. Every frozen behavior, format invariant, security check, correctness gate, performance budget, and process rule (`W3-D1..W3-D6` in `runtime/DECISIONS.md`) was satisfied without workarounds.
- **Unverified hardware path:** `runtime/xlm_x86_avx2` (containing the opt-in AVX2+FMA `f32`/`q8`/`q4` kernels) compiled cleanly with `-Werror` for `x86_64-apple-macos` and has full `--selftest` coverage, but remains **UNVERIFIED** at runtime until executed on an x86-64 CPU.
- **Baseline binary retained:** `runtime/xlm_preW3` is kept alongside `runtime/xlm` per the W3 contract so `test_12` and `bench_runtime --baseline runtime/xlm_preW3` remain reproducible.
