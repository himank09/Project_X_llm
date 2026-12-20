# Proposal W5 (superseded 2026-12-20 by contracts/W5_windows_linux_x86.md after Himank's decisions): Windows and Linux x86-64 builds

**Status: PROPOSAL, awaiting Himank's decisions. Not started.** Written by Rook on 2026-12-20. It becomes a contract only after the decisions below are made, and starts only after W3 and W4 land, because it edits `runtime/xlm.c`.

## What the runtime depends on today (counted in `runtime/xlm.c` and `runtime/*.h`)

| Dependency | Uses | Linux x86-64 | Windows x86-64 |
|---|---:|---|---|
| `mmap` / `munmap` (`sys/mman.h`, `fcntl.h`) | 17 | works as is | needs `CreateFileMapping` + `MapViewOfFile` + `UnmapViewOfFile` |
| pthreads (mutex, cond, create, join) | about 35 | works as is | needs Win32 `SRWLOCK` + `CONDITION_VARIABLE` + `_beginthreadex`, or a winpthreads build |
| `sysconf` (CPU count) | 1 | works | `GetSystemInfo` / `GetActiveProcessorCount` |
| `clock_gettime` | 1 | works | `QueryPerformanceCounter` |
| `unistd.h` | 3 | works | not available with MSVC |
| `<stdatomic.h>` | 1 | works | MSVC supports C11 atomics only with `/std:c11 /experimental:c11atomics`; clang-cl and MinGW work |
| AVX2/FMA kernels (`<immintrin.h>`) | opt-in build | GCC/Clang `-mavx2 -mfma` | MSVC `/arch:AVX2`; clang-cl `-mavx2 -mfma` |
| `-Werror`, `-pthread` in the Makefile | build | works | the Makefile is POSIX; Windows needs its own build script |
| Binary-mode file I/O | stdio | works | `fopen(..., "rb")` is required everywhere; text mode would corrupt files on `\r\n` |
| Command-line text (`--text`, `--chat`) | argv | UTF-8 | the Windows console code page isn't UTF-8 by default: needs `wmain` + conversion, or a UTF-8 manifest |

## Proposed approach

1. **One portability layer**, `runtime/platform.h`, with thin wrappers: `xlm_map_file`, `xlm_unmap`, `xlm_thread_*`, `xlm_mutex_*`, `xlm_cond_*`, `xlm_ncpu`, and `xlm_now`. POSIX implementations come from today's code, moved unchanged; Win32 implementations are new. `xlm.c` calls only the wrappers.
2. **Frozen:** every macOS and Linux output stays byte-identical to the pre-W5 binary (same test as W2/W3).
3. **Linux x86-64:** builds with the existing Makefile (`gcc` and `clang`). Tests: `test_runtime.py`, the ASan/UBSan fuzz (Linux has the best sanitizer support), the `--selftest` AVX2 check, and decode speed.
4. **Windows x86-64:** builds with clang-cl or MinGW-w64 (decision 1 below), via `runtime/build_windows.bat` or CMake (decision 2). Tests: the same Python test file (Python on Windows) plus a decode-speed run. ASan is available on MSVC and clang-cl; UBSan isn't on MSVC.
5. **Cross-check:** for 3 models × 3 prompts × f32/q8/q4, logits within 1e-4 and identical greedy tokens across macOS ARM, Linux x86, and Windows x86. This is the first real check of the AVX2 path, which is UNVERIFIED today.

## Decisions for Himank

1. **Windows compiler:** clang-cl (recommended: same compiler family as macOS, full C11 atomics, AVX2 flags match) / MinGW-w64 GCC / MSVC `cl`.
2. **Windows build tool:** a plain `build_windows.bat` (recommended: no new dependency) / CMake for all three OSes.
3. **Where x86 tests run:** a Windows PC and a Linux PC you own (recommended: real hardware, which D20 asks for) / a cloud VM (costs money; quote first) / GitHub Actions `windows-latest` + `ubuntu-latest` runners (free for public repos; needs the repo on GitHub, which it isn't yet) / installing Rosetta on this Mac, which only covers macOS-x86 and not Windows or Linux, so it doesn't satisfy D20 on its own.
4. **Windows text input:** `wmain` with UTF-16 → UTF-8 conversion (recommended: works on every Windows console) / an app manifest that sets the UTF-8 code page (Windows 10 1903 and later only).

## Who builds it

Antigravity under contract W5, after W3 and W4, inside `runtime/` only. Rook verifies. The test runs on real x86 machines need whoever has those machines: Himank or a CI runner.
