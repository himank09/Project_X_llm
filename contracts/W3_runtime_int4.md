# Contract W3: int4 weights for the C runtime (finishes chunk C7)

Owner: Antigravity agent. Reviewer: Rook. Written 2026-12-20.

## Goal

Add a `q4` weight type so the model fits and runs faster on 16 GB Intel/AMD/Apple CPUs, with no change to the existing `f32` and `q8` paths.

## Files

- **You own (may edit):** everything inside `runtime/`.
- **Off limits:** every file outside `runtime/` (`model/`, `train/`, `prep/`, `evaluate/`, `eval/`, `data/`, `tokenizer/`, `contracts/`, `SECURITY.md`, root docs). Read them if useful; never write them. Do not run anything that writes outside `runtime/`.
- No new dependencies. No downloads. No network.

## Frozen (must stay byte-identical)

1. For `f32` and `q8` files: `xlm` stdout, `--dump-logits` output, and exit codes for every existing invocation, including the `ids: a,b,c` line, compared against the current `runtime/xlm` build. Save the current binary as `runtime/xlm_preW3` before you change anything, and compare against it.
2. `export_xlm(...)`'s existing positional and keyword arguments and their behavior. Files exported with `weight_type` `f32` or `q8` must be byte-identical to today's.
3. The header layout in `runtime/FORMAT.md`. `q4` uses the existing `weight_type` field (value `2`) and `group_size`; no new header fields.
4. All W2 protections: header limits, `--sha256`, vocab binding, no auto-discovery. `q4` files get the same checks.

## The q4 format (fixed by this contract)

- `weight_type == 2`. Symmetric per-group int4 along `cols`, `n_groups = cols / group_size`.
- `group_size` must be even, divide `dim` and `ffn_dim`, and be in `2..4096`. Anything else is rejected at load, before allocation.
- Per tensor, in order, starting on the tensor's 64-byte-aligned offset: `scales` (`rows * n_groups` little-endian `float32`, `scale = max(|group|) / 7.0`; a zero group gets scale `0`), then the packed values, 2 per byte, `q = clamp(round(w / scale), -7, 7)`. Store `q + 8` in 4 bits; the **low nibble is the even column**. Code `0` (value -8) never appears; a loader that sees it rejects the file.
- Same tensors as `q8` are quantized; norms stay `f32`, exactly as in `q8`.
- Document it in `runtime/FORMAT.md` next to `q8`.

## Required work

1. Exporter: `export_xlm(..., weight_type="q4", group_size=G)` in `runtime/export.py`.
2. Loader plus matvec for `q4` in the portable C build, threaded like `q8`. An AVX2 kernel goes in the opt-in `xlm_x86_avx2` build only, behind `--selftest`, and stays marked UNVERIFIED until it runs on x86.
3. Correctness: a Python reference that dequantizes the q4 file and runs `runtime/ref_forward.py`. C logits must match that reference to `max abs diff <= 1e-4` on at least 3 random models (2 shapes, 2 group sizes) and 3 prompts.
4. Quality report: on a randomly initialized model and the same prompts, report q4 vs f32 logit error (mean and max) and top-1 agreement, next to q8 vs f32. These are reported, not gated: a random model can't measure real quality.
5. Size and speed: file size for f32, q8, and q4, plus decode tok/s (1 and 8 threads, positions 1/256/1000), with interleaved runs, mean and worst. `q8` and `f32` speed must not regress by more than 5%.
6. Security: extend `runtime/fuzz.py` with q4 files. Run at least 50,000 q4 cases under ASan/UBSan, plus 1,000 of the existing f32/q8 cases as a regression check. Zero crashes, sanitizer reports, and timeouts required.
7. Tests: add to `runtime/test_runtime.py`. The whole file must still run in 75 s or less.

## Process rules

- Log every decision in `runtime/DECISIONS.md` as `W3-D1`, `W3-D2`, and so on: what you chose, why, and the alternatives.
- If the contract is wrong or impossible, stop and write the problem in `runtime/DECISIONS.md` instead of working around it. Never silently change a frozen behavior.
- Finish with `runtime/REPORT_W3.md`: what was built, every number above with the command that produced it, and any deviations.
