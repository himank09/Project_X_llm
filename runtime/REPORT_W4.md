# Report: Contract W4 — Stop at EOS (`--stop-eos`) and Chat Mode (`--chat`) in the C Runtime (`runtime/`)

**Date:** 2026-12-20 22:19:40 IST  
**Owner:** Antigravity  
**Contract:** `contracts/W4_runtime_chat.md` (including the 2026-12-20 22:03 D23 Addendum, building on Contracts W1–W3)  
**Scope:** Strictly `runtime/` only (`bpe_encode.h`, `xlm.c`, `test_runtime.py`, `fuzz.py`, `DECISIONS.md` `W4-D1..W4-D5`, `REPORT_W4.md`, baseline backup `xlm_preW4`, and compiled binaries `xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`, `xlm_x86_avx2`). Zero files outside `runtime/` were written; zero new dependencies, downloads, or network calls.  
**Host & Toolchain:** Apple M6 (`arm64-apple-darwin27.3.0`), Apple clang 21.0.0 (`-O3 -std=c11 -Wall -Wextra -Werror`), `.venv/bin/python` (Python 3.14.11).

---

## 1. Baseline Backup & What Was Built

1. **Pre-W4 Baseline Saved (`runtime/xlm_preW4`):**
   - Copied the W3-verified `runtime/xlm` to `runtime/xlm_preW4` before any edits (`SHA-256: 4a9d1793e0c79bf22cd7dcf887b005909640226d23fd3278bb2bfef34a42f43b`; post-W4 `runtime/xlm` `SHA-256: 14dadf40b91f2aa115f5ec2e96426a7274463e8f68477facba1480c8c11000a6`).
2. **Exact-String Special Token Lookup (`runtime/bpe_encode.h`):**
   - Added `vocab_find_special(const Vocab *v, const char *token, uint32_t *out_id)` returning `VOCAB_LOOKUP_OK`, `VOCAB_LOOKUP_NOT_FOUND`, or `VOCAB_LOOKUP_AMBIGUOUS` (`W4-D1`).
   - On `.vocab` v2 (`vocab_size >= 256`), scans strictly the special-token slice `[256 + n_merges, vocab_size)` so BPE merges can never shadow special tokens; on `.vocab` v1 (or `vocab_size < 256`), scans `[0, vocab_size)`. Never assumes special token count or fixed index (supports the 16 D23 specials as well as arbitrary counts and orders).
   - Skips allocating the 1.38 MB `BpePieceCache` in `bpe_encode_utf8()` when `utf8_len <= 1U` (`W4-D5`).
3. **`--stop-eos`, `--chat`, and `--chat-ids-only` (`runtime/xlm.c`):**
   - **`--stop-eos`** (opt-in): looks up `<|eos|>` by exact string in the loaded `--vocab` (failing closed if `--vocab` is omitted, or `<|eos|>` is missing or duplicated, even with `--steps 0`). Terminates generation immediately after sampling `<|eos|>` without feeding it back into `forward_token`; prints `<|eos|>` in the `ids:` line and omits only the trailing `<|eos|>` from `text:`; uses `n_generated` in `--bench` (`W4-D2`).
   - **`--chat "<user text>"`**: requires a v2 `--vocab` (enforcing all W2/W3 protections), implies `--stop-eos`, rejects combinations with `--ids`, `--text`, `--text-file`, `--encode-only`, `--encode-batch`, or `--selftest`, looks up `<|user|>`, `<|assistant|>`, and `<|eos|>` fail-closed, and builds the prompt via `build_chat_prompt_ids()` as `[<|user|>] + encode("\n") + encode(user_text, allow_special=False) + encode("\n") + [<|assistant|>] + encode("\n")` (`W4-D2`). Prints `ids: ...` and `text: ...` without prompt role tokens or trailing `<|eos|>`, while printing any other generated special (e.g., `<|calc|>`) as its literal string per the W4 Addendum.
   - **`--chat-ids-only`**: standalone parity mode (`xlm --chat-ids-only --vocab <path> --chat "<user text>"`) sharing `build_chat_prompt_ids()` without loading a model or running inference, rejecting conflicting model/prompt/`--stop-eos` flags (`W4-D3`, `W4-D5`).
4. **Tests & Fuzzer (`runtime/test_runtime.py`, `runtime/fuzz.py`):**
   - Added `test_15` (frozen byte-identity vs. `runtime/xlm_preW4` across 24 invocations + `f32`/`q8`/`q4` `--dump-logits` + non-stopping EOS), `test_16` (250-string parity + 40 rich-merge `\n\n`/special-substring + 25 shuffled-specials parity vs. `train.sft.template.prompt_ids` + 23 fail-closed ASan/UBSan cases), and `test_17` (deterministic 1-layer SwiGLU EOS-forcing tiny model across `f32`/`q8`/`q4`, step-0/mid-seq/short/zero steps, `--text --stop-eos`, v1 vocab, `--chat` with literal `<|calc|>`, `--dump-logits`, `--bench`, and W2 protections under ASan/UBSan) (`W4-D4`, `W4-D5`).
   - Extended `runtime/fuzz.py` with `--chat-cases` covering 10 dedicated W4 ASan/UBSan mutation and adversarial CLI/UTF-8/vocab/model families (`W4-D4`, `W4-D5`).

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

Baseline & binary SHA-256 check (`shasum -a 256 runtime/xlm_preW4 runtime/xlm`):
```text
4a9d1793e0c79bf22cd7dcf887b005909640226d23fd3278bb2bfef34a42f43b  runtime/xlm_preW4
14dadf40b91f2aa115f5ec2e96426a7274463e8f68477facba1480c8c11000a6  runtime/xlm
```

---

## 3. Summary of Required W4 Numbers

| Requirement | Metric | Measured Result | Producing Command |
|---|---|---|---|
| Frozen #1/#2 (`xlm_preW4` parity) | Existing invocations byte-identical (stdout, `--dump-logits`, exit codes, non-stopping EOS) | **24/24 invocations + 3/3 (`f32`/`q8`/`q4`) `--dump-logits` byte-identical; 0 diffs** | `PYTHONDONTWRITEBYTECODE=1 XLM_REQUIRE_PREW3=1 XLM_REQUIRE_PREW4=1 .venv/bin/python -B -m unittest -v runtime/test_runtime.py` (`test_15`) |
| Required #3 (`--chat` prompt parity vs `train.sft.template.prompt_ids`) | Exact ID sequence matches across adversarial corpus (16-special D23 + rich `\n\n`/special-substring merge + 7-special shuffled-order vocabs) | **250/250** primary + **40/40** rich-merge + **25/25** shuffled-specials (**315/315 total, 0 mismatches**) | Same (`test_16`) |
| Required #1/#2/#4 + Addendum (EOS stop & `--chat` output) | Deterministic tiny model forcing `O -> <|calc|> -> K -> <|eos|> -> !...` across `f32`/`q8`/`q4` | Stops at exact step **3** (`4` IDs in `ids:`, `text: O<|calc|>K` with literal `<|calc|>` and no `<|eos|>`/role tokens); step-0 EOS stops at `1` ID (`text: `); without `--stop-eos` runs all `8/8` steps (`O<|calc|>K<|eos|>!!!!`) | Same (`test_17`) |
| Fail-closed validation | Missing `--vocab`, missing/duplicate `<|eos|>`/`<|user|>`/`<|assistant|>`, v1 vocab on `--chat`, invalid UTF-8 argv, `max_seq` overflow, flag conflicts | **23/23** rejected cleanly under ASan/UBSan (`0` sanitizer reports) | Same (`test_16`) |
| Required #5 (ASan/UBSan fuzzing) | Dedicated `--chat` / `--stop-eos` cases + regression cases under `xlm_asan` (`-fsanitize=address,undefined`, `abort_on_error=1`) | **12,000** W4 `--chat`/`--stop-eos` cases + **1,000** regression (**13,000** total) in **30.37 s** (**428.08 cases/s**): **0 crashes, 0 sanitizer reports, 0 timeouts, 0 bypasses** | See Section 4 |
| Required #6 (`runtime/test_runtime.py` runtime <= 75 s) | Full runtime test suite | **17/17 tests OK in 9.245 s** | See Section 5.1 |
| Regression gate (`model/test_model.py`) | Unmodified model-to-runtime acceptance suite | **3/3 tests OK in 0.625 s** (`MLX vs C runtime max abs diff: 7.15e-07`) | See Section 5.2 |

---

## 4. Security: ASan/UBSan Mutation Fuzzing (12,000 W4 `--chat`/`--stop-eos` + 1,000 Regression)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m runtime.fuzz --file-cases 500 --cli-cases 200 --q4-cases 300 --chat-cases 12000 --seed 20261225 --workers 8 --batch-size 500 --checkpoint <scratch>/w4_fuzz_final.ckpt.jsonl
```

- **Dedicated W4 `--chat`/`--chat-ids-only`/`--stop-eos` cases executed:** **12,000** (`w4_chat_ids_valid`: 1,800; `w4_chat_ids_bad_utf8`: 1,200; `w4_chat_gen`: 1,200; `w4_stop_eos_gen`: 1,200; `w4_chat_max_seq`: 1,200; `w4_fail_closed`: 1,200; `w4_flag_conflict`: 1,200; `w4_corrupt_vocab`: 1,200; `w4_corrupt_xlm`: 1,200; `w4_chat_bad_utf8_model`: 600)
- **Existing W2/W3 regression cases executed:** **1,000** (`500` corrupted `f32`/`q8` `.xlm`/`.vocab` + `200` CLI/`--text`/`--encode-batch` + `300` `q4`)
- **Total executed under `xlm_asan`:** **13,000 cases** in **30.37 s** (**428.08 cases/s**, 8 workers)
- **Result:** **PASS — 0 crashes, 0 AddressSanitizer/UndefinedBehaviorSanitizer reports, 0 timeouts, 0 validation bypasses** (`4,906` exit code `0`, `8,094` clean error exits)

Verbatim summary JSON:
```json
{
  "status": "PASS",
  "seed": 20261225,
  "target_cases": 13000,
  "target_corrupted_file_cases": 500,
  "target_cli_and_text_cases": 200,
  "target_q4_cases": 300,
  "target_chat_cases": 12000,
  "executed_cases": 13000,
  "executed_corrupted_file_cases": 500,
  "executed_cli_and_text_cases": 200,
  "executed_q4_cases": 300,
  "executed_chat_cases": 12000,
  "stopped_by_2h_cap": false,
  "workers": 8,
  "wall_seconds": 30.37,
  "cases_per_second": 428.08,
  "exit_code_0": 4906,
  "clean_error_exits": 8094,
  "crashes": 0,
  "sanitizer_reports": 0,
  "timeouts": 0,
  "validation_bypasses": 0,
  "failures": []
}
```

---

## 5. Test Suite Verification

### 5.1 Runtime Test Suite (`runtime/test_runtime.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 XLM_REQUIRE_PREW3=1 XLM_REQUIRE_PREW4=1 .venv/bin/python -B -m unittest -v runtime/test_runtime.py
```

Verbatim output (**17/17 tests OK in 9.245 s**, well within the 75 s limit):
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

----------------------------------------------------------------------
Ran 17 tests in 9.245s

OK
```

### 5.2 Unmodified Model Acceptance Gate (`model/test_model.py`)

Command:
```bash
PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -B -m unittest -v model/test_model.py
```

Verbatim output (**3/3 tests OK in 0.625 s**):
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
Ran 3 tests in 0.625s

OK
```

---

## 6. Two-Track Pre-Ship Review & Deviations

- **Two-track independent read-only review:**
  - **Literal track:** 0 Critical, 0 High, 0 Medium, 4 Low.
  - **Intent track:** 0 Critical, 0 High, 2 Medium, 3 Low.
  - All Medium findings (`--chat-ids-only --stop-eos` conflict guard and `\n\n`/special-substring merge tokenizer coverage in `test_16`) plus high-value Low findings (skipping 1.38 MB cache allocation on 1-byte encode, strict CSV split in `test_16`, explicit `--text --stop-eos` unit assertion in `test_17`, and `timeouts == 0` in `fuzz.py --replay`) were resolved and logged in `W4-D5`, followed by a clean rebuild and full re-run of tests and fuzzing.
- **Contract deviations:** None. Every frozen behavior, required flag, parity target, stop behavior test, fuzz target, D23 Addendum rule, and scope boundary (`runtime/` only) was met without workarounds.
- **Baseline binary retained:** `runtime/xlm_preW4` is kept alongside `runtime/xlm` so `test_15` (`XLM_REQUIRE_PREW4=1`) remains reproducible.
