# Contract W5: Windows and Linux x86-64 builds of the runtime (D20, D25)

Owner: Antigravity agent. Reviewer: Rook. Written 2026-12-20 ~22:58 IST from `contracts/W5_windows_linux_x86_PROPOSAL.md` (keep it for the dependency inventory).

## Himank's decisions (2026-12-20)

1. Windows compiler: **clang-cl**.
2. Build tool: **a plain `runtime/build_windows.bat`**, next to the existing Makefile.
3. **Start now.** The x86 test runs happen on GitHub Actions `windows-latest` and `ubuntu-latest` once Himank creates the repo (D25). No Rosetta (D26).
4. Windows text input: **`wmain` + UTF-16 → UTF-8 conversion**.

## Files

- **You own:** everything inside `runtime/`, **plus one new file: `.github/workflows/runtime-x86.yml`**.
- **Off limits:** every other file outside `runtime/`. No pushes, no repo creation, no network beyond what the local build needs (nothing), no new dependencies on macOS.

## Frozen

On macOS, every existing invocation (`--ids`, `--text`, `--text-file`, `--chat`, `--stop-eos`, `--chat-ids-only`, `--calc`, `--calc-eval`, `--calc-eval-batch`, `--calc-tool-only`, `--encode-only`, `--encode-batch`, `--dump-logits`, `--selftest`, `--bench` output fields) stays byte-identical in stdout, stderr, and exit code against `runtime/xlm_preW5` (save it first), for f32, q8, and q4. All W2/W3/W4/W6 protections and formats stay unchanged.

## Required

1. **`runtime/platform.h`:** the thin wrappers from the proposal (file mapping, threads, mutex, condition variable, CPU count, monotonic clock). The POSIX implementations are today's code moved unchanged; the Win32 ones use `CreateFileMapping`/`MapViewOfFile`, `SRWLOCK`/`CONDITION_VARIABLE`, `_beginthreadex`, `GetActiveProcessorCount`, and `QueryPerformanceCounter`. After this change, `xlm.c` and the headers make **no** direct POSIX calls.
2. **Windows specifics:**
   - binary-mode file I/O everywhere;
   - `wmain` converts the UTF-16 command line to UTF-8 before the existing parser runs, and stdout writes raw UTF-8 bytes (no text-mode `\n`→`\r\n` translation for the `ids:` and `text:` lines; document the exact choice);
   - paths with non-ASCII characters open correctly.
3. **Builds:**
   - `runtime/build_windows.bat` builds `xlm.exe` (portable plus NEON-free scalar paths), `xlm_avx2.exe`, and `xlm_asan.exe`, all with clang-cl;
   - the Makefile gains Linux x86-64 targets with gcc and clang (portable, AVX2, ASan/UBSan);
   - macOS builds unchanged, still `-Werror` clean.
4. **CI workflow `.github/workflows/runtime-x86.yml`:**
   - `ubuntu-latest` and `windows-latest` jobs that build every target;
   - run `--selftest` (the first real AVX2 check);
   - run `runtime/test_runtime.py` (or a documented x86 subset if some tests are macOS-only, listing each skip and its reason);
   - run a calc-eval parity batch vs `calc.calc()` and an encoder parity batch;
   - run a short ASan fuzz on Linux;
   - emit a JSON artifact with logits from 3 fixed models × 3 prompts × f32/q8/q4.
   - It must also pass `actionlint`-style sanity: valid YAML, pinned action versions by full commit SHA, `permissions: contents: read`.
5. **Cross-platform logits check:** a script `runtime/xcheck.py` that takes the CI JSON artifacts and the macOS run, and asserts logits within 1e-4 and identical greedy tokens. Run it now on macOS against itself, as a self-check.
6. **What can and can't be verified now:** this Mac can't run Windows or x86 binaries. Build what's possible locally (macOS frozen checks, at least compile-checking the Win32 code paths with clang targeting `x86_64-pc-windows-msvc` if available, otherwise say so), and mark everything x86 and Windows as **UNVERIFIED until CI runs**. Never claim an x86 result you didn't run.
7. Tests stay in `runtime/test_runtime.py` (75 s or less on macOS). Log decisions in `runtime/DECISIONS.md` as `W5-D1`, `W5-D2`, and so on. Finish with `runtime/REPORT_W5.md`.

## Process rules

If anything is wrong or impossible, stop and write it in `runtime/DECISIONS.md`. Never change a frozen behavior.
