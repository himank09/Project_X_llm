# Contract W5 Report: Windows and Linux x86-64 Runtime Builds (D20, D25)

- **Date:** 2026-12-20 23:26:51 IST
- **Contract:** `contracts/W5_windows_linux_x86.md`
- **Host verified on:** macOS ARM64 (`Darwin arm64`, Apple clang 21.0.0 `clang-2100.5.3.3`, Python 3.14.11, Unicode 16.0.0, NumPy 2.5.5)
- **x86-64 Linux & Windows status:** **Verified 2026-12-21.** Both CI jobs pass (run 50765050186), and the macOS reference matches all five x86-64 builds (see the cross-platform row in section 3).

---

## 1. Files Created / Modified (Boundary Check)

Only files inside `runtime/` plus `.github/workflows/runtime-x86.yml` were created or modified:

| File | Status | Lines | Purpose |
|---|---:|---:|---|
| `runtime/xlm_preW5` | Saved baseline | binary | Byte-for-byte copy of pre-W5 `runtime/xlm` (`sha256: 3eb15435c3607b4b6fb1299235a2cffc9ea835f3a18708403cc33d82ae1eaf1c`) |
| `runtime/platform.h` | New | 661 | Thin POSIX/Win32 portability layer (mmap, file I/O, UTF-8↔UTF-16 paths, `wmain` helpers, binary stdio, threads, mutex, condvar, CPU count, monotonic clock) |
| `runtime/xlm.c` | Modified | 2,970 | Removed all direct POSIX headers/calls; uses `platform.h` exclusively; adds `#ifdef _WIN32 int wmain(...)` entry point |
| `runtime/sha256.h` | Modified | — | Removed `<unistd.h>`/`pread`; replaced `sha256_fd` with `sha256_file` over `XlmFile` |
| `runtime/bpe_encode.h` | Modified | — | Removed `<fcntl.h>`/`<sys/stat.h>`/`<unistd.h>`/`open`/`fstat`/`read`/`close`; uses `XlmFile` |
| `runtime/Makefile` | Modified | 76 | Added `platform.h` to `HDRS`; added `linux-gcc`, `linux-clang`, and `linux-all` targets; kept macOS targets unchanged |
| `runtime/build_windows.bat` | New (CRLF, 3,805 B) | 95 | `clang-cl` build script for `xlm.exe` (portable scalar), `xlm_avx2.exe` (AVX2+FMA), `xlm_st.exe` (single-threaded), and `xlm_asan.exe` (+ `clang_rt.asan_dynamic*.dll` staging) |
| `runtime/xcheck.py` | New | 525 | Deterministic 3 models × 3 prompts × f32/q8/q4 logits JSON dumper, cross-platform comparator (`<= 1e-4`, identical greedy tokens & `model_sha256`), `self-check`, and `calc-parity` |
| `runtime/verify_encoder.py` | Modified | — | Added `--bin`, `--asan-bin`, `--skip-build`, `--parity-only`, binary stdout CRLF rejection, and sanitizer env/stderr enforcement |
| `runtime/test_runtime.py` | Modified | — | Added cross-platform Windows/Linux support with documented skips, fixed AVX2-vs-scalar `xlm_st` bit-exactness checks (`test_02`, `test_13`), added `test_22_w5_frozen_parity_and_cross_platform` |
| `.github/workflows/runtime-x86.yml` | New | 238 | `ubuntu-latest` + `windows-latest` CI workflow (`permissions: contents: read`, pinned full-SHA actions, all targets, `--selftest`, `test_runtime.py`, calc/encoder parity, Linux ASan fuzz, 3×3×3 logits artifacts) |
| `runtime/DECISIONS.md` | Appended | — | Logged `W5-D1` through `W5-D6` |
| `runtime/REPORT_W5.md` | New | — | This verification report |

---

## 2. Verified Local Checks on macOS ARM64

Every number below was measured on the final unmodified code.

### 2.1 Baseline Backup & Final macOS Build (`-Werror` Clean)

Command:
```bash
cp -p runtime/xlm runtime/xlm_preW5 && shasum -a 256 runtime/xlm runtime/xlm_preW5
make -C runtime clean all single portable asan x86_avx2
./runtime/xlm --selftest
./runtime/xlm_st --selftest
./runtime/xlm_portable --selftest
./runtime/xlm_asan --selftest
shasum -a 256 runtime/xlm_preW5 runtime/xlm runtime/xlm_st runtime/xlm_portable runtime/xlm_asan runtime/xlm_x86_avx2
```

Results:
- All 5 macOS targets (`xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`, `xlm_x86_avx2`) compiled with exit code `0` under `-Wall -Wextra -Werror`.
- `--selftest` results:
  - `xlm`: `SELFTEST backend=neon shapes=13 f32_max_diff=9.537e-06 q8_max_diff=3.052e-05 q4_max_diff=3.815e-05 PASS`
  - `xlm_st`: `SELFTEST backend=neon shapes=13 f32_max_diff=9.537e-06 q8_max_diff=3.052e-05 q4_max_diff=3.815e-05 PASS`
  - `xlm_portable`: `SELFTEST backend=portable shapes=13 f32_max_diff=0.000e+00 q8_max_diff=0.000e+00 q4_max_diff=0.000e+00 PASS`
  - `xlm_asan`: `SELFTEST backend=neon shapes=13 f32_max_diff=9.537e-06 q8_max_diff=3.052e-05 q4_max_diff=3.815e-05 PASS`
  - `xlm_x86_avx2`: cross-compiled to `Mach-O 64-bit executable x86_64` (`-target x86_64-apple-macos -mavx2 -mfma`); execution **UNVERIFIED until CI runs** (no Rosetta, D26).
- Final binary SHA-256 digests:
  - `runtime/xlm_preW5`: `3eb15435c3607b4b6fb1299235a2cffc9ea835f3a18708403cc33d82ae1eaf1c`
  - `runtime/xlm`: `055419f09583749f264e034121fb5a1f5624fbbff29b139945b6b1cda26ced49`
  - `runtime/xlm_st`: `e50bb7c8dd975848e18266d55dd01071817a768ab78fae9460110c1d42a125a5`
  - `runtime/xlm_portable`: `6871ebf83e8b74678154ee9fcecd4af4bed923029db14feaf8e9092812e26dd8`
  - `runtime/xlm_asan`: `ec866b49ddd46770f96a9ce9261daf83cd3f5109f4a33ff6ddb30b7e165bf747`
  - `runtime/xlm_x86_avx2`: `10d5834f93085d29f3bd1fd227e58cad07a1d69532c62b4fd8eb8ffc6d66224f`

### 2.2 POSIX-Isolation Audit

Command:
```bash
.venv/bin/python -c '
import re
from pathlib import Path
rt = Path("runtime")
files = ["xlm.c", "sha256.h", "bpe_encode.h", "simd_kernels.h", "calc.h", "unicode_tables.h"]
pat = re.compile(r"(#\s*include\s*<(?:unistd|fcntl|sys/mman|sys/stat|pthread|time)\.h>|\b(?:open|close|read|pread|fstat|mmap|munmap|clock_gettime|sysconf|pthread_[a-z_]+|fopen)\s*\(|\b(?:MAP_FAILED|S_ISREG|O_RDONLY|CLOCK_MONOTONIC|_SC_NPROCESSORS_ONLN|__asm__)\b)")
for fn in files:
    code = re.sub(r"/\*.*?\*/", "", (rt / fn).read_text(encoding="utf-8"), flags=re.S)
    for ln, line in enumerate(code.splitlines(), 1):
        m = pat.search(line)
        if m:
            raise SystemExit(f"POSIX hit in {fn}:{ln}: {m.group(0)}")
print("FINAL POSIX-isolation audit PASS: 0 hits across", ", ".join(files))
'
```

Result: `FINAL POSIX-isolation audit PASS: 0 hits across xlm.c, sha256.h, bpe_encode.h, simd_kernels.h, calc.h, unicode_tables.h` (exit code `0`).

### 2.3 Full `runtime/test_runtime.py` + Frozen Parity vs `xlm_preW5` (and `preW3`/`preW4`/`preW6`)

Command:
```bash
XLM_REQUIRE_PREW3=1 XLM_REQUIRE_PREW4=1 XLM_REQUIRE_PREW5=1 XLM_REQUIRE_PREW6=1 \
  .venv/bin/python -m unittest -v runtime/test_runtime.py
```

Results (wall time: **15.733 s**, budget `<= 75 s`):
- **21 / 22 tests PASSED** (`test_02` through `test_22`), including:
  - `test_02` (f32 C vs numpy, full size len 1/17/200): max abs diff `1.609e-06`, `5.245e-06`, `5.484e-06`; MT==1T==ST bit-exact.
  - `test_03` (KV cache vs full recompute): f32 vs numpy `5.066e-07`, f32 vs fresh-C `0.000e+00`, q8 vs fresh-C `0.000e+00`.
  - `test_04` (q8 vs f32, 64 positions): `max_abs_diff=6.4562e-02`, `cosine_flat=0.999694`, `cosine_min=0.999644`, `top1_agreement=100.00%`.
  - `test_06`–`test_10`, `test_14`, `test_16`, `test_17`, `test_19`, `test_20`, `test_21`: all W1/W2/W3/W4/W6 parity, hardening, and ASan/UBSan checks PASS (`0` mismatches across 500 encoder strings, 250 chat prompts, 77+22,000 calc expressions, 250 `tool_output` sequences, non-zero-attn `--calc` KV/RoPE diff `4.768e-07`).
  - `test_12` (vs `xlm_preW3`): PASS (byte-identical f32/q8 stdout, `--dump-logits`, exit codes).
  - `test_13` (q4 across 5 models, gs=64/32/16/6): `max_diff=4.888e-06`, KV diff vs C `0.000e+00`, vs ref `3.576e-07`, `3T==1T` bit-exact.
  - `test_15` (vs `xlm_preW4`): PASS across 24 invocations + f32/q8/q4 `--dump-logits`.
  - `test_18` (vs `xlm_preW6`): PASS across 18 invocations + f32/q8/q4 `--chat --dump-logits`.
  - **`test_22` (W5 frozen parity vs `xlm_preW5` + UTF-8 paths + binary LF stdout + dir rejection):** PASS across **35 invocations** (`--selftest`, `--encode-only`, `--encode-batch`, `--chat-ids-only`, `--calc-eval`, `--calc-eval-batch`, `--calc-tool-only`, `--sha256` match/mismatch, unrecorded `vocab_sha256` warn-once, missing/dir/bad-flag errors, and full `f32`/`q8`/`q4` matrix for `--ids` greedy/sampled, `--text`, `--text-file`, `--stop-eos`, `--chat` without `--calc`, and `--chat --calc`), plus byte-identical `f32`/`q8`/`q4` `--dump-logits` and identical `--bench` field keys (`BENCH`, `ENCODE`, `ENCODE_BATCH`, `CHAT_IDS`), non-ASCII UTF-8 paths (`dir_café_日本語_🚀`), zero `\r\n` bytes in stdout, and clean `"not a regular file"` directory rejection under ASan/UBSan.
- **1 / 22 sandbox-environment error (`test_01_numpy_vs_mlx_cpu`):**
  - Errored in the sandboxed shell with `ImportError: [metal::load_device] No Metal device available. This typically occurs in headless, sandboxed, or virtualized macOS sessions where the GPU is not accessible.` (`runtime/ref_forward.py` and `bench/bench_mlx.py` were untouched in W5; outside the sandbox Metal is available on this Mac, while on Linux/Windows x86-64 CI `test_01` is explicitly skipped because MLX is macOS-only).

### 2.4 `runtime/xcheck.py` macOS Self-Check, Calc Parity, and Encoder Parity

Commands:
```bash
.venv/bin/python runtime/xcheck.py self-check --bin runtime/xlm --compare-bin runtime/xlm_portable \
  --save-json <scratch>/logits_macos_selfcheck.json
.venv/bin/python runtime/xcheck.py calc-parity --bin runtime/xlm --count 2000
.venv/bin/python runtime/verify_encoder.py --skip-build --parity-only --bin runtime/xlm --asan --asan-bin runtime/xlm_asan
```

Results:
- **`xcheck.py self-check` (27 cases = 3 models × 3 prompts × f32/q8/q4, artifact size 3,653,928 bytes):**
  - `xlm` vs `xlm` (repeat): `overall_max_abs_diff = 0.0` (`f32=0.0`, `q8=0.0`, `q4=0.0`), `0` SHA mismatches, `0` greedy token mismatches, `pass: true`.
  - `xlm` (NEON) vs `xlm_portable`: `overall_max_abs_diff = 8.345e-07` (`f32=8.345e-07`, `q8=5.662e-07`, `q4=6.557e-07`, worst case `m2_medium_gs32/f32/p2_len37`), `0` SHA mismatches, `0` greedy token mismatches, `pass: true` (`<= 1e-4`).
- **`xcheck.py calc-parity`:** `2,077 / 2,077` (`77` `calc/vectors.jsonl` + `2,000` generated), `0` mismatches, `pass: true`.
- **`verify_encoder.py --parity-only --asan`:** `2,547 / 2,547` strings (`247` T1 fixtures = 16,025 tokens; `2,000` generated = 179,895 tokens; `300` real chunks = 81,620 tokens), `0` mismatches in both release and ASan, `end_to_end_text_vs_ids_identical: true`.

### 2.5 Workflow YAML & `actionlint`-Style Sanity Check

Command:
```bash
ruby -ryaml -e '
doc = YAML.safe_load(File.read(".github/workflows/runtime-x86.yml"))
raise "permissions" unless doc["permissions"] == {"contents" => "read"}
jobs = doc["jobs"]
raise "jobs" unless jobs.keys.sort == ["linux-x86_64", "windows-x86_64"]
uses_n = 0
jobs.each do |jn, j|
  raise "#{jn} env" unless j["env"].is_a?(Hash) && j["env"]["ASAN_OPTIONS"]
  j["steps"].each_with_index do |s, i|
    if s["uses"]
      uses_n += 1
      raise "#{jn} step #{i}" unless s["uses"] =~ %r{\A[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\z}
    elsif s["run"]
      raise "#{jn} step #{i}" unless ["bash", "pwsh", "cmd"].include?(s["shell"])
      if s["shell"] == "pwsh"
        raise "#{jn} step #{i}: missing PSNativeCommandUseErrorActionPreference" unless s["run"].include?("PSNativeCommandUseErrorActionPreference = $true")
      end
    end
  end
end
puts "FINAL YAML + actionlint-style checks PASS (jobs=#{jobs.keys.join(",")}, pinned_uses=#{uses_n})"
'
```

Result: `FINAL YAML + actionlint-style checks PASS (jobs=linux-x86_64,windows-x86_64, pinned_uses=6)` (note `actionlint` binary is not installed on this Mac; verified via Ruby Psych YAML + static validator above).

### 2.6 Local Win32 `clang-cl` Syntax Check (Scratch Stubs Only)

Apple Clang on macOS supports `--driver-mode=cl --target=x86_64-pc-windows-msvc` (defining `_WIN32=1`, `_MSC_VER=1933`, `_M_X64=100`, `__STDC_VERSION__=201112L`, `__AVX2__=1`, `__FMA__=1`), but macOS has **no Windows SDK or MSVC UCRT headers** (`windows.h`, `stdio.h`, `io.h`, `process.h` fail with file-not-found natively). To catch C11/Win32 syntax, type, format, and `/W4 /WX` warning issues locally, all 4 Windows configurations were syntax-checked against minimal Win32/UCRT declaration stubs (with Clang's real `<immintrin.h>` and `<stdatomic.h>`):

Command (abbreviated; stubs written in artifact scratch dir):
```bash
clang --driver-mode=cl --target=x86_64-pc-windows-msvc \
  /nologo -m64 /std:c11 /W4 /WX /D_CRT_SECURE_NO_WARNINGS \
  /I<scratch>/win32_stubs /clang:-fsyntax-only <flags> -- runtime/xlm.c
```

Results (syntax-only against scratch stubs):
- `win32-portable` (`/DXLM_NO_SIMD`): `rc=0`
- `win32-avx2` (`/arch:AVX2 /clang:-mfma`): `rc=0`
- `win32-st` (`/DXLM_NO_SIMD /DXLM_NO_THREADS`): `rc=0`
- `win32-asan` (`/clang:-fno-omit-frame-pointer -fsanitize=address`): `rc=0`

This confirms syntax/type cleanliness of our `#ifdef _WIN32` branches, **not** linking or execution against the real Windows SDK/UCRT.

---

## 3. Items UNVERIFIED Until CI Runs (Required #6)

Every x86-64 and Windows item below is explicitly **UNVERIFIED until CI runs** on GitHub Actions `ubuntu-latest` and `windows-latest`:

| Item | Status | How CI Verifies It |
|---|---|---|
| Linux x86-64 builds (`gcc` + `clang`: portable, AVX2, ASan/UBSan via `make -C runtime linux-all`) | **UNVERIFIED until CI runs** | `linux-x86_64` job in `.github/workflows/runtime-x86.yml` |
| Windows x86-64 builds (`clang-cl` via `runtime/build_windows.bat`: `xlm.exe`, `xlm_avx2.exe`, `xlm_st.exe`, `xlm_asan.exe` + ASan DLL staging) | **UNVERIFIED until CI runs** | `windows-x86_64` job in `.github/workflows/runtime-x86.yml` |
| Real x86-64 AVX2+FMA `--selftest` (`backend=avx2+fma PASS`) on Linux & Windows | **UNVERIFIED until CI runs** | `--selftest` steps on `ubuntu-latest` and `windows-latest` |
| `runtime/test_runtime.py` on Linux & Windows x86-64 (documented skips: `test_01` MLX macOS-only; pre-W* macOS baselines; Windows raw-byte argv → `--text-file`/`--calc-eval-batch`) | **UNVERIFIED until CI runs** | `unittest` steps on both runners |
| Calc-eval parity batch & BPE encoder parity batch on Linux & Windows x86-64 | **UNVERIFIED until CI runs** | `xcheck.py calc-parity` and `verify_encoder.py --parity-only --asan` on both runners |
| Linux ASan/UBSan/LSan short fuzz pass (`1,300` cases) | **UNVERIFIED until CI runs** | `runtime/fuzz.py` step on `ubuntu-latest` |
| Cross-platform logits comparison (`macOS ARM` vs `Linux x86-64` vs `Windows x86-64`, `<= 1e-4` & identical greedy tokens) | **Verified 2026-12-21:** macOS arm64 vs all 5 x86-64 builds from run 50765050186, 27 cases each, max abs diff 8.9e-07 (portable) / 6.6e-07 (AVX2), greedy tokens identical. No CI job runs this comparison yet. | Download `runtime-logits-linux-x86_64` & `runtime-logits-windows-x86_64` artifacts and run `python runtime/xcheck.py compare logits_macos.json logits_linux_*.json logits_windows_*.json` |
| Pinned GitHub Action SHAs in `.github/workflows/runtime-x86.yml` (`actions/checkout`, `actions/setup-python`, `actions/upload-artifact`) | **UNVERIFIED (no network during W5)** | Before first push, run `git ls-remote https://github.com/actions/<repo>.git refs/tags/<tag>` to confirm the 3 SHAs |

---

## 4. Two-Track Pre-Ship Review Summary

Two independent read-only subagents reviewed all W5 changes:
- **Literal review:** 2 Critical (`build_windows.bat` parse-time `%VSWHERE%` expansion; Windows `clang_rt.asan_dynamic*.dll` staging), 1 High (`pwsh` native exit-code handling), 3 Medium (`_fileno >= 0` guard before `_setmode`, sanitizer env/stderr in `verify_encoder.py`, `/clang:-fno-omit-frame-pointer` instead of `/Oy-`), 4 Low (`write_bytes` LF in `test_22`, `platform.h` include order in `sha256.h`/`bpe_encode.h`, `clean` `.dSYM` cleanup, `argv[0] == NULL` guard).
- **Intent review:** 1 Critical (`test_02`/`test_13` comparing AVX2 `xlm_bin` vs scalar `xlm_st` with `np.array_equal`), 3 High (`pwsh` exit-code handling, job-level `ASAN_OPTIONS`/`UBSAN_OPTIONS`, expanded `test_22` frozen parity matrix), 2 Medium (`-m64` in `build_windows.bat`, required UNVERIFIED/offline-SHA/`.gitignore` disclosures), 2 Low (`sys.platform == "darwin"` gate on `xlm_preW*`, canonical 27-key check in `xcheck.py` + `text=False` CRLF check in `verify_encoder.py`).

All Critical, High, Medium, and Low findings were fixed and re-verified on macOS before writing this report.

### Off-Limits Follow-Up Note for Himank
`.gitignore` is outside W5's write boundary and currently does not ignore `runtime/xlm_preW*`, `runtime/xlm_gcc_*`, `runtime/xlm_clang_*`, `runtime/*.exe`, `runtime/*.dll`, `runtime/*.obj`, `runtime/*.pdb`, or `runtime/*.ilk`. Consider adding those before creating/pushing the GitHub repo.
