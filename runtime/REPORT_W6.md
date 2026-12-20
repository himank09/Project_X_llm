# Report: Contract W6 — Calculator Tool in the C Runtime (`runtime/`, D23)

**Date:** 2026-12-20 22:48:42 IST  
**Owner:** Antigravity  
**Contract:** `contracts/W6_runtime_calc.md` (building on verified Contracts W1–W4)  
**Scope:** Strictly `runtime/` only (`calc.h`, `xlm.c`, `bpe_encode.h`, `Makefile`, `test_runtime.py`, `fuzz.py`, `DECISIONS.md` `W6-D1..W6-D5`, `REPORT_W6.md`, baseline backup `xlm_preW6`, and compiled binaries `xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`, `xlm_x86_avx2`). Zero files outside `runtime/` were written (`calc/`, `train/`, `evaluate/`, and `tokenizer/` verified unmodified against `logs/antigravity/W6_pre_snapshot.sha`); zero new dependencies, downloads, or network calls.  
**Host & Toolchain:** Apple Silicon (`arm64-apple-darwin`), Apple clang (`-O3 -std=c11 -Wall -Wextra -Werror`), `.venv/bin/python` (Python 3.14).

---

## 1. Baseline Backup & What Was Built

1. **Pre-W6 Baseline Saved (`runtime/xlm_preW6`):**
   - Saved the W4-verified `runtime/xlm` as `runtime/xlm_preW6` before any edits (`SHA-256: 14dadf40b91f2aa115f5ec2e96426a7274463e8f68477facba1480c8c11000a6`; post-W6 `runtime/xlm` `SHA-256: 3eb15435c3607b4b6fb1299235a2cffc9ea835f3a18708403cc33d82ae1eaf1c`).
2. **Calculator Evaluator (`runtime/calc.h`, `W6-D1`):**
   - Implemented `calc_eval(const char *expr, char *out, size_t outsz)` and `calc_eval_len(const char *expr, size_t len, char *out, size_t outsz)` as a standalone, pure-C11 recursive-descent parser over the exact `calc/calc.py` grammar (`MAX_LEN = 200`, `MAX_DEPTH = 32`, `|x| <= 1e300` and `isfinite(x)` checked after every operation; no `system`, `eval`, or dynamic code).
   - Uses exact IEEE-754 hex-float constants (`CALC_PI`, `CALC_E`), the same 19 `libm` functions (`sqrt`, `cbrt` via `copysign(pow(fabs(x), 1.0/3.0), x)` / `0.0` for `0`, `abs`, `exp`, `ln`, `log`/`log10`, `log2`, `sin`, `cos`, `tan`, `asin`, `acos`, `atan`, `sinh`, `cosh`, `tanh`, `floor`/`ceil` with `-0.0 -> +0.0`), ascending double factorial `1*2*...*n` for integers `0..170` with `<= 1e300` checked after every multiply, underflow-safe `strtod()`, and deterministic integer (`|x| < 1e15`, `-0 -> "0"`) vs. `snprintf("%.10g")` formatting.
3. **Tool Loop & CLI Flags (`runtime/xlm.c`, `runtime/bpe_encode.h`, `W6-D2`, `W6-D3`, `W6-D5`):**
   - **`--calc`** (opt-in): requires a v2 `--vocab` with BPE merges; looks up `<|calc|>`, `<|result|>`, and `<|end_calc|>` by exact string via `lookup_special_or_fail()` (failing closed on missing or duplicate specials, even with `--steps 0`). Implements `calc_tool_output()` matching `train/sft/template.py` `tool_output()` (backward scan for open `<|calc|>` with no intervening `<|end_calc|>`/`<|result|>`, stack-bounded 200-byte raw-byte ASCII check matching Python `decode(..., errors="replace") + isascii()`, encoding result with `allow_special=False` followed by `<|end_calc|>`). Tool tokens do not count toward `--steps`; more than **16** calls in one generation stops cleanly (exit `0`) with a clear stderr note (`note: stopping generation after exceeding 16 --calc tool calls`); dynamic `max_seq` exhaustion also stops cleanly with a stderr note. Non-`--calc` runs stay on the untouched pre-W6 path.
   - **`--calc-eval "<expr>"`**: evaluates `<expr>` via `calc_eval()`, prints `<result>\n`, and exits `0` with no model needed.
   - **`--calc-eval-batch <path>`** and **`--calc-tool-only --vocab <path> --ids <csv>`**: standalone parity helpers sharing `calc_eval_len()` and `calc_tool_output()`, failing closed on all conflicting flags (including `--temp`, `--top-p`, `--seed`).
   - Raised `bpe_encode_utf8()` auto-cache threshold (`runtime/bpe_encode.h`) from `utf8_len > 1U` to `utf8_len >= 64U` so short tool results skip allocating a 1.38 MiB `BpePieceCache` per call.
4. **Tests & Fuzzer (`runtime/test_runtime.py`, `runtime/fuzz.py`, `W6-D4`, `W6-D5`):**
   - Added `test_18..test_21` covering frozen byte-identity vs. `runtime/xlm_preW6`, all 77 `calc/vectors.jsonl` pairs + 22,000 generated/adversarial expressions + 1-ulp audit, 250 synthetic `tool_output()` sequences across 3 vocabs + 21 fail-closed checks, and deterministic `--chat --calc` / `--ids --calc` end-to-end tests (`f32`/`q8`/`q4`, exact `--steps` budget, non-zero-attention KV/RoPE parity vs. `ref_forward.py`, 16-call vs. 17th-call stop, dynamic `max_seq` stop, `xlm_st`/`xlm_portable`).
   - Extended `runtime/fuzz.py` with `--calc-eval-cases` (100% direct `--calc-eval`) and `--calc-gen-cases` (70% live non-zero-step `--calc` generation + 30% tool/batch/fail-closed/corrupt cases).

---

## 2. Build, `--selftest`, & Binary Checksums

Command:
```bash
make -B -C runtime all single portable asan x86_avx2 && ./runtime/xlm --selftest && ./runtime/xlm_st --selftest && ./runtime/xlm_portable --selftest && ./runtime/xlm_asan --selftest && file runtime/xlm_x86_avx2 && shasum -a 256 runtime/xlm_preW6 runtime/xlm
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
14dadf40b91f2aa115f5ec2e96426a7274463e8f68477facba1480c8c11000a6  runtime/xlm_preW6
3eb15435c3607b4b6fb1299235a2cffc9ea835f3a18708403cc33d82ae1eaf1c  runtime/xlm
```

---

## 3. Summary of Required W6 Numbers

| Requirement | Metric | Measured Result | Producing Command |
|---|---|---|---|
| Frozen #1/#2 (`xlm_preW6` parity) | Existing invocations (`--ids`, `--text`, `--text-file`, `--encode-only`, `--encode-batch`, `--selftest`, `--stop-eos`, `--chat`, `--chat-ids-only`, calc-emitting model without `--calc`, `--dump-logits`) | **18/18 invocations (stdout, exit code, non-usage stderr) + 3/3 (`f32`/`q8`/`q4`) `--chat --dump-logits` byte-identical to `xlm_preW6`; 0 diffs** | `PYTHONDONTWRITEBYTECODE=1 XLM_REQUIRE_PREW3=1 XLM_REQUIRE_PREW4=1 XLM_REQUIRE_PREW6=1 .venv/bin/python -B -m unittest -v runtime/test_runtime.py` (`test_18`) |
| Required #4a (`calc/vectors.jsonl` parity) | Exact match on all pairs in read-only `calc/vectors.jsonl` (note: file contains **77** pairs vs. "79" in contract prose; logged in `W6-D1`) | **77/77 pairs identical (0 mismatches)** via direct `xlm_asan --calc-eval` | Same (`test_19`) |
| Required #4b (20,000+ expression parity) | Random grammar walks + all listed adversarial edge cases (nesting 30–33, length 199–201, `1e300`, factorial `165..171`, tiny/huge exponents, `-0`, `0^0`, `(-8)^(1/3)`, unknown names, unbalanced parens, trailing garbage, unicode digits, tabs/newlines, embedded NUL) | **22,000/22,000 byte-identical to `calc.calc()` (0 mismatches)** in both release (`xlm`) and ASan (`xlm_asan`) | Same (`test_19`) |
| Required #4c (`tool_output()` parity) | Synthetic generated-id sequences (no-open-call, `<|end_calc|>`/`<|result|>` between, nested `<|calc|>`, multi-call, raw NUL/invalid-UTF-8/`>200` bytes, 3 vocabs) | **250/250 exact ID-list matches (0 mismatches)** + **21/21** fail-closed checks under ASan/UBSan | Same (`test_20`) |
| Required #2 (`--calc` live loop) | End-to-end `--chat --calc` (`f32`/`q8`/`q4`), `--steps` budget exclusion, KV/RoPE parity, 16-call ok vs. 17th-call stop, dynamic `max_seq` stop | Exact `6*7 -> 42` in `--steps 7` (tool tokens excluded); non-zero-attn KV/RoPE `max_abs_diff = 4.768e-07 <= 1e-4`; **16** calls complete cleanly, **17th** call stops with stderr note (`16` `<|end_calc|>`, `17` `<|result|>`); `max_seq=40` stops cleanly; `0` ASan/UBSan reports | Same (`test_21`) |
| Required #5 (ASan/UBSan fuzzing) | >=20,000 `--calc-eval` + >=2,000 `--calc` generation + regression cases under `xlm_asan` (`-fsanitize=address,undefined`, `abort_on_error=1`) | **22,000** direct `--calc-eval` + **2,800** live `steps >= 1` `--calc` generation (+ **1,200** tool/batch/fail-closed/corrupt + **1,300** W2/W3/W4 regression = **27,300 total**) in **47.79 s** (**571.2 cases/s**): **0 crashes, 0 sanitizer reports, 0 timeouts, 0 bypasses** | See Section 5 |
| Required #6 (Cross-platform 1-ulp audit) | Parity expressions whose non-zero double result sits within 1 ulp of a `%.10g` rounding boundary | **`calc/vectors.jsonl` (77): 0 non-zero libm vectors** (closest: `#32 exp(1)` at **92,222 ulps**; integer-branch literal `123456789012345` + exact zero `-0`/`0*-1`); **22,000 corpus: 9 non-zero** (**3 libm `pow()`** + **6 exact/subnormal literals**) | See Section 4 |
| Required #7 (`runtime/test_runtime.py` <= 75 s) | Full runtime test suite (Contracts W1–W6) | **21/21 tests OK in 12.728 s** | See Section 6.1 |
| Regression checks | `model/test_model.py` and `calc/test_calc.py` | `model/test_model.py`: **3/3 OK in 0.591 s** (`MLX vs C max_abs_diff = 7.15e-07`); `calc/test_calc.py`: **3/3 OK in 0.122 s** | See Sections 6.2–6.3 |

---

## 4. Cross-Platform 1-ulp `%.10g` Rounding Boundary Audit (for W5 on x86)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -c "
import json, math
from decimal import Decimal
from calc.calc import evaluate, format_result, CalcError
from runtime.test_runtime import _build_w6_parity_expressions_20k

rows = [json.loads(l) for l in open('calc/vectors.jsonl') if l.strip()]
min_libm = None
for idx, r in enumerate(rows):
    try:
        x = evaluate(r['input'])
    except CalcError:
        continue
    if x != 0.0:
        d = Decimal(x)
        step10 = Decimal(10) ** (d.adjusted() - 9)
        q = d / step10
        nearest_half = round(q - Decimal('0.5')) + Decimal('0.5')
        dist_ulps = float(abs(d - nearest_half * step10)) / math.ulp(x)
        if any(fn in r['input'] for fn in ['sqrt','cbrt','ln','log','sin','cos','tan','asin','acos','atan','exp','sinh','cosh','tanh','^','!']):
            if min_libm is None or dist_ulps < min_libm[0]:
                min_libm = (dist_ulps, idx+1, r['input'], format_result(x))
print('Closest libm vector in calc/vectors.jsonl to %.10g midpoint:', min_libm)

exprs = _build_w6_parity_expressions_20k()
hits = []
for idx, s in enumerate(exprs):
    try:
        x = evaluate(s)
    except CalcError:
        continue
    if x == 0.0:
        continue
    g0 = '%.10g' % x
    up1 = math.nextafter(x, math.inf)
    dn1 = math.nextafter(x, -math.inf)
    if ('%.10g' % up1 != g0) or ('%.10g' % dn1 != g0):
        hits.append((idx, s, format_result(x), '%.10g' % dn1, g0, '%.10g' % up1))
print(f'22k corpus non-zero 1-ulp %.10g hits: {len(hits)}')
for h in hits:
    print(' ', h)
"
```

Verbatim output:
```text
Closest libm vector in calc/vectors.jsonl to %.10g midpoint: (92222.256915968, 32, 'exp(1)', '2.718281828')
22k corpus non-zero 1-ulp %.10g hits: 9
  (34, '1e-320', '9.999888672e-321', '9.994948015e-321', '9.999888672e-321', '1.000482933e-320')
  (42, '5e-324', '4.940656458e-324', '0', '4.940656458e-324', '9.881312917e-324')
  (43, '-5e-324', '-4.940656458e-324', '-9.881312917e-324', '-4.940656458e-324', '-0')
  (164, '9.9999999995e-5', '0.0001', '9.999999999e-05', '0.0001', '0.0001')
  (171, '1.2345678905', '1.23456789', '1.23456789', '1.23456789', '1.234567891')
  (172, '1.2345678915', '1.234567892', '1.234567891', '1.234567892', '1.234567892')
  (717, '-.287^588', '-1.716137021e-319', '-1.716186427e-319', '-1.716137021e-319', '-1.716087614e-319')
  (1060, '48.967 / 47.9095**+-e**0.21e-60', '2345.984487', '2345.984486', '2345.984487', '2345.984487')
  (1518, '.374^743 /\t(18.7310)', '2.349825618e-319', '2.349776212e-319', '2.349825618e-319', '2.349875025e-319')
```

**Guidance for W5 (x86-64 glibc / Windows UCRT):**
- **`calc/vectors.jsonl` (77 vectors):** **0** non-zero vectors sit within 1 ulp of a `%.10g` rounding boundary. Every libm vector in `calc/vectors.jsonl` has at least **92,222 ulps** of margin (`#32 exp(1)` is closest), so all 77 vectors are insensitive to 1-ulp libm differences across macOS/glibc/UCRT. (Only exact integer literal `#42 123456789012345` sits on the `x == floor(x)` vs. `%.10g` format branch, and exact zeroes `#10 -0`, `#11 0*-1` are pure arithmetic.)
- **22,000 generated/adversarial corpus:** **3 libm `pow()` expressions** sit within 1 ulp of a `%.10g` rounding boundary and should be re-checked on x86-64 / Windows:
  1. `-.287^588` -> `-1.716137021e-319` (subnormal `pow` output where 1 ulp = `4.94e-324`)
  2. `48.967 / 47.9095**+-e**0.21e-60` -> `2345.984487` (`-1 ulp` rounds to `2345.984486`)
  3. `.374^743 /\t(18.7310)` -> `2.349825618e-319` (subnormal `pow` output)
  (The other 6 hits are exact decimal/subnormal literals `1e-320`, `5e-324`, `-5e-324`, `9.9999999995e-5`, `1.2345678905`, `1.2345678915` that test `strtod`/`printf` ties-to-even rounding rather than libm.)

---

## 5. Security: ASan/UBSan Mutation Fuzzing (22,000 `--calc-eval` + 4,000 `--calc-gen` + 1,300 Regression)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m runtime.fuzz --file-cases 500 --cli-cases 200 --q4-cases 300 --chat-cases 300 --calc-eval-cases 22000 --calc-gen-cases 4000 --seed 20261226 --workers 8 --batch-size 500 --checkpoint <scratch>/w6_fuzz_final.ckpt.jsonl
```

- **Direct `--calc-eval "<expr>"` cases executed:** **22,000** (`w6_calc_eval_grammar`: 8,800; `w6_calc_eval_adversarial`: 5,500; `w6_calc_eval_noise`: 4,400; `w6_calc_eval_raw_bytes`: 3,300)
- **Live non-zero-step `--calc` generation cases executed:** **2,800** (`w6_calc_chat_gen`: 1,200; `w6_calc_ids_gen`: 600; `w6_calc_loop_limits`: 400; `w6_calc_maxseq_stop`: 400; `w6_calc_text_gen`: 200)
- **Additional W6 tool/batch/fail-closed/corrupt cases executed:** **1,200** (`w6_calc_tool_only`: 200; `w6_calc_eval_batch_valid`: 101; `w6_calc_eval_batch_corrupt`: 99; `w6_calc_fail_closed`: 200; `w6_calc_flag_conflict`: 200; `w6_calc_corrupt_vocab`: 200; `w6_calc_corrupt_xlm`: 200)
- **W2/W3/W4 regression cases executed:** **1,300** (`500` f32/q8 files + `200` CLI/`--text` + `300` q4 + `300` W4 chat/EOS)
- **Total executed under `xlm_asan`:** **27,300 cases** in **47.79 s** (**571.2 cases/s**, 8 workers)
- **Result:** **PASS — 0 crashes, 0 AddressSanitizer/UndefinedBehaviorSanitizer reports, 0 timeouts, 0 validation bypasses** (`25,451` exit code `0`, `1,849` clean error exits)

Verbatim summary JSON:
```json
{
  "status": "PASS",
  "seed": 20261226,
  "target_cases": 27300,
  "target_corrupted_file_cases": 500,
  "target_cli_and_text_cases": 200,
  "target_q4_cases": 300,
  "target_chat_cases": 300,
  "target_calc_eval_cases": 22000,
  "target_calc_gen_cases": 4000,
  "executed_cases": 27300,
  "executed_corrupted_file_cases": 500,
  "executed_cli_and_text_cases": 200,
  "executed_q4_cases": 300,
  "executed_chat_cases": 300,
  "executed_calc_eval_cases": 22000,
  "executed_calc_gen_cases": 4000,
  "stopped_by_2h_cap": false,
  "workers": 8,
  "wall_seconds": 47.79,
  "cases_per_second": 571.2,
  "exit_code_0": 25451,
  "clean_error_exits": 1849,
  "crashes": 0,
  "sanitizer_reports": 0,
  "timeouts": 0,
  "validation_bypasses": 0,
  "failures": []
}
```

---

## 6. Test Suite Verification

### 6.1 Runtime Test Suite (`runtime/test_runtime.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 XLM_REQUIRE_PREW3=1 XLM_REQUIRE_PREW4=1 XLM_REQUIRE_PREW6=1 .venv/bin/python -B -m unittest -v runtime/test_runtime.py
```

Verbatim output (**21/21 tests OK in 12.728 s**, well within the 75 s limit):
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
test_12_w3_frozen_f32_q8_vs_preW3 (runtime.test_runtime.TestRuntimeContract.test_12_w3_frozen_f32_q8_vs_preW3)
W3 Test: Frozen export_xlm bytes and f32/q8 runtime behavior match pre-W3 byte-for-byte. ...   [Test 12] Frozen export_xlm and f32/q8 stdout, --dump-logits, and exit codes byte-identical to xlm_preW3
ok
test_13_w3_q4_correctness_models_prompts_and_kv (runtime.test_runtime.TestRuntimeContract.test_13_w3_q4_correctness_models_prompts_and_kv)
W3 Test: C q4 logits match Python dequantize + ref_forward <= 1e-4 across 3+ models, 2+ shapes, 3 group sizes, 3 prompts, zero-groups, and KV cache. ...   [Test 13] q4 parity PASS across 5 models (3 shapes, gs=64/32/16/6, 3 prompts each, golden wire-bytes, 3T==1T bit-exact): max_diff=4.888e-06, KV diff vs C=0.000e+00, vs ref=3.576e-07
ok
test_14_w3_q4_validation_code0_and_w2_protections_asan (runtime.test_runtime.TestRuntimeContract.test_14_w3_q4_validation_code0_and_w2_protections_asan)
W3 Test: q4 rejects bad group_size and code 0 (-8), and enforces all W2 protections under ASan/UBSan. ...   [Test 14] q4 header/group_size (15), code-0 SWAR+tail+layer (6), --sha256, vocab_sha256, no-autodiscovery, --text, and NaN-scale verified under ASan/UBSan
ok
test_15_w4_frozen_behavior_vs_preW4 (runtime.test_runtime.TestRuntimeContract.test_15_w4_frozen_behavior_vs_preW4)
W4 Frozen #1/#2: existing invocations stay byte-identical to xlm_preW4, including non-stopping EOS. ...   [Test 15] Frozen parity vs xlm_preW4 PASS across 24 invocations + f32/q8/q4 --dump-logits + non-stopping EOS
ok
test_16_w4_chat_prompt_parity_250_and_validation_asan (runtime.test_runtime.TestRuntimeContract.test_16_w4_chat_prompt_parity_250_and_validation_asan)
W4 Required #2/#3: 250-string --chat-ids-only parity vs train.sft.template.prompt_ids + fail-closed checks. ...   [Test 16] --chat-ids-only parity PASS: 250/250 strings (0 mismatches) + 40 rich-merge (\n\n & special-substring) + 25 shuffled-specials + 23 fail-closed cases under ASan/UBSan
ok
test_17_w4_stop_eos_and_chat_generation_asan (runtime.test_runtime.TestRuntimeContract.test_17_w4_stop_eos_and_chat_generation_asan)
W4 Required #1/#2/#4 + Addendum: deterministic EOS stop behavior, --chat output, and literal <|calc|>. ...   [Test 17] Deterministic EOS stop (step-0, mid-seq, short-steps, steps=0, v1 vocab) + --chat (f32/q8/q4, literal <|calc|>, --dump-logits, W2 protections) PASS under ASan/UBSan
ok
test_18_w6_frozen_behavior_vs_preW6 (runtime.test_runtime.TestRuntimeContract.test_18_w6_frozen_behavior_vs_preW6)
W6 Frozen #1/#2: existing invocations (including --stop-eos, --chat, --chat-ids-only) stay byte-identical to xlm_preW6. ...   [Test 18] Frozen parity vs xlm_preW6 PASS across 18 invocations + f32/q8/q4 --chat --dump-logits (including calc-emitting model without --calc)
ok
test_19_w6_calc_eval_vectors_and_20k_parity (runtime.test_runtime.TestRuntimeContract.test_19_w6_calc_eval_vectors_and_20k_parity)
W6 Required #1/#3/#4/#6: 77 calc/vectors.jsonl pairs, 22,000 generated/adversarial parity, 1-ulp check. ...   [Test 19] --calc-eval parity PASS: 77/77 vectors.jsonl + 22,000/22,000 generated/adversarial (0 mismatches, release & ASan); non-zero 1-ulp %.10g: vectors=0 (fmt-branch=['123456789012345']), 22k_corpus=9
ok
test_20_w6_tool_output_parity_200_and_validation_asan (runtime.test_runtime.TestRuntimeContract.test_20_w6_tool_output_parity_200_and_validation_asan)
W6 Required #2/#4: >=200 synthetic tool_output() parity cases + fail-closed special/vocab checks. ...   [Test 20] tool_output() parity PASS: 250/250 synthetic sequences (3 vocabs, 0 mismatches) + 21 fail-closed cases under ASan/UBSan
ok
test_21_w6_calc_generation_loop_and_limits_asan (runtime.test_runtime.TestRuntimeContract.test_21_w6_calc_generation_loop_and_limits_asan)
W6 Required #2: end-to-end --chat --calc across f32/q8/q4, steps budget, 16-call cap, max_seq, --bench. ...   [Test 21] --calc generation loop PASS: f32/q8/q4 --chat --calc (steps budget, --dump-logits, --bench), non-zero-attn KV/RoPE diff=4.768e-07, xlm_st/xlm_portable, final-step call, step-0 error call, 16-call ok vs 17th-call stop, and max_seq stop under ASan/UBSan
ok

----------------------------------------------------------------------
Ran 21 tests in 12.728s

OK
```

### 6.2 Model Acceptance Gate (`model/test_model.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest -v model/test_model.py
```

Verbatim output (**3/3 tests OK in 0.591 s**):
```text
test_1_structure (model.test_model.TestModel.test_1_structure) ... ok
test_2_seam_to_runtime (model.test_model.TestModel.test_2_seam_to_runtime) ... 
  MLX vs ref_forward max abs diff: 2.38e-07
  MLX vs C runtime max abs diff: 7.15e-07
ok
test_3_training_step (model.test_model.TestModel.test_3_training_step) ... 
  loss 6.250 -> 0.489
ok

----------------------------------------------------------------------
Ran 3 tests in 0.591s

OK
```

### 6.3 Reference Calculator Suite (`calc/test_calc.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest -v calc/test_calc.py
```

Verbatim output (**3/3 tests OK in 0.122 s**):
```text
test_1_matches_python_arithmetic (calc.test_calc.TestCalc.test_1_matches_python_arithmetic) ... ok
test_2_safety (calc.test_calc.TestCalc.test_2_safety) ... ok
test_3_runtime_vectors_current (calc.test_calc.TestCalc.test_3_runtime_vectors_current) ... ok

----------------------------------------------------------------------
Ran 3 tests in 0.122s

OK
```

---

## 7. Two-Track Pre-Ship Review & Notes

- **Two-track independent read-only review:**
  - **Literal track:** 0 Critical, 0 High, 1 Medium (non-zero-attention KV-cache/RoPE logit parity check in `test_21`), 3 Low (rejecting `--temp`/`--top-p`/`--seed` on standalone W6 modes, avoiding 1.38 MiB `BpePieceCache` allocation on short tool results, adding a `max_seq=40` loop seed model in `fuzz.py`).
  - **Intent track:** 0 Critical, 2 High (rebalancing `fuzz.py` so direct `--calc-eval` >= 20,000 and live `steps >= 1` `--calc` generation >= 2,000 unambiguously; writing `W6-D*` in `DECISIONS.md` and `REPORT_W6.md`), 2 Medium (1-ulp audit over both `vectors.jsonl` and the 22k corpus separating exact-zero noise; live div-by-zero & `--text --calc` fuzzing), 3 Low (`stderr` parity in `test_18` + `xlm_st`/`xlm_portable` smoke checks, live `--chat --calc` missing-special checks in `test_20`, sampling flags on standalone W6 modes).
  - Every finding from both tracks was fixed (`W6-D5`), followed by a clean rebuild of all 5 targets, the full 27,300-case ASan/UBSan fuzz pass, and all 21 `runtime/test_runtime.py` + 3 `model/test_model.py` + 3 `calc/test_calc.py` tests.
- **Reference note:** `calc/vectors.jsonl` and `calc/calc.py` `VECTOR_INPUTS` contain **77** pairs (contract prose says "79"); documented in `W6-D1`, verified `77/77`, and `calc/` left untouched.
- **Baseline binary retained:** `runtime/xlm_preW6` is kept alongside `runtime/xlm` so `test_18` (`XLM_REQUIRE_PREW6=1`) remains reproducible.
