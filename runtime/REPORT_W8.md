# Contract W8 Report: Local Browser Student App (`xlm --serve`)

**Date:** 2026-12-22 22:05 IST  
**Decisions implemented:** D48 (local browser app), D49 (SVG and Mermaid drawn as `<img>`, matplotlib shown as code, zero model code execution), D50 (server inside `xlm`, assets embedded in the binary), D51 (one pinned MIT Mermaid release with license and SHA-256 recorded).

---

## 1. What Was Built

### C Runtime & Embedded Server (`runtime/`)
- **[serve.h](serve.h)** and **[serve.c](serve.c)**:
  - Single-threaded HTTP/1.1 subset server bound strictly to `127.0.0.1` (`INADDR_LOOPBACK`, ephemeral port `--port 0` default, no bind-address flag).
  - 256-bit session token generated from OS CSPRNG (`arc4random_buf` on macOS/BSD, `getrandom` on Linux, `BCryptGenRandom` on Windows); refuses to start on CSPRNG failure; printed once to stdout as `Vyom is running at http://127.0.0.1:PORT/#t=<64hex>`.
  - Secure `--open` launch flow: writes an owner-only (`0600` / owner-only DACL) HTML redirect file in the per-user temp directory, launches via fixed argv (`open` / `xdg-open` / `ShellExecuteW`, never a shell string), and deletes the launch file on the first authenticated `/api/chat` request or at exit.
  - Per-request enforcement: `Host` exact match (`127.0.0.1:PORT` or `localhost:PORT`, else 403), request line ≤ 8 KiB (414), headers ≤ 16 KiB and ≤ 64 headers (431), body ≤ 64 KiB (413), 10 s read timeout (408), 10 s write stall timeout, `Connection: close`, RFC 7230 §6.6 graceful close drain on early errors, full security headers (`Content-Security-Policy`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`), zero CORS headers, and log lines restricted to `HTTP <METHOD> <PATH_NO_QUERY> <STATUS>` (never token or message content).
  - `POST /api/chat`: `Origin` check (403), constant-time `X-Vyom-Token` header check (401; query/cookie tokens ignored), `Content-Type: application/json` check (415), strict UTF-8 validation (no NUL, no overlongs/surrogates), recursive-descent RFC 8259 JSON parser with depth ≤ 8, ≤ 32 messages, ≤ 16 KiB per message content, strict alternating `user`/`assistant` ending in `user`, unknown keys rejected (400).
  - Multi-turn prompt builder matching `train/sft/template.py` `render()` + inference suffix (`<|user|>\n...\n<|assistant|>\n`), encoding each message separately with `allow_special=False` and always recomputing history `{"calc": expr}` outputs via `calc_eval_len`.
  - Memory trimming: drops oldest whole `(user, assistant)` pairs when `prompt + max_new > min(model.max_seq, 1024)` and returns `413` if the newest user turn plus `max_new` alone does not fit.
  - SSE streaming (`text/event-stream; charset=utf-8`): incremental UTF-8 accumulator across byte-level BPE tokens, flushed per token (`token`, `calc`, `done`, `error`), calculator always enabled (`MAX_CALLS=16` → `ended: "calc_loop"`), immediate stop on client disconnect/failed write.
  - Standalone test/fuzz hooks sharing the exact same C parsers and prompt builder: `--serve-prompt-ids`, `--serve-fuzz-http`, `--serve-fuzz-json`.
- **[xlm.c](xlm.c)**, **[Makefile](Makefile)**, **[build_windows.bat](build_windows.bat)**:
  - Wired `--serve`, `--port`, `--max-new` (default 384, refused > 768 or 0), `--open`, and standalone W8 test/fuzz modes without altering any pre-existing CLI path.
  - All 5 macOS targets (`xlm`, `xlm_st`, `xlm_portable`, `xlm_asan`, `xlm_x86_avx2`) compile cleanly with `-Wall -Wextra -Werror` (`xlm` is 3.6 MiB including embedded Mermaid).
  - Windows `build_windows.bat` updated to compile `xlm.c serve.c` and link `kernel32.lib ws2_32.lib bcrypt.lib shell32.lib advapi32.lib`.

### Web Page & Asset Embedding (`runtime/web/`)
- **[index.html](web/index.html)**, **[app.css](web/app.css)**, **[app.js](web/app.js)**:
  - Strict CSP compliance (zero inline scripts, zero inline styles, zero external URLs, system fonts only).
  - Reads `#t=<token>` from `location.hash`, strips it immediately with `history.replaceState`, holds token in closure memory only, and sends it solely in `X-Vyom-Token`.
  - Model output reaches the DOM strictly through `textContent` and DOM APIs (zero `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`).
  - SVG (` ```svg ` fences and bare `<svg>...</svg>`) and Mermaid (` ```mermaid ` fences rendered with `securityLevel: "strict"`, `startOnLoad: false`, `htmlLabels: false`) are both displayed exclusively as `<img src="data:image/svg+xml;base64,...">` (256 KiB cap), with a `Show code` toggle and fallback `"Couldn't draw this diagram"` + source code on failure.
  - Python/Matplotlib fences display as code with `Copy` and an `ⓘ` infobox explaining Vyom does not execute code.
  - Calculator calls render inline as `Calculator: <expr> = <result>`; memory drops display `"Earlier messages are no longer in Vyom's memory"` with an `ⓘ` infobox explaining the 1,024-token limit.
  - Controls: `New chat` (no `window.confirm`), `Stop` (`AbortController`), `Copy` on every answer and code card, Light / Dark / High contrast theme pills with visible `:focus-visible` outlines, empty/loading/error states.
- **[embed_assets.py](embed_assets.py)** → **[web_assets.h](web_assets.h)**:
  - Verifies `MERMAID.sha256` before embedding `/`, `/app.js`, `/app.css`, `/vendor/mermaid.min.js` as C byte arrays with SHA-256 digests; `--check` fails non-zero on any byte diff.

---

## 2. Pinned Mermaid Release (D51)

- **Package & Version:** `mermaid@11.16.1` (standalone UMD bundle, zero dynamic chunk imports)
- **License:** MIT — committed at [MERMAID_LICENSE](web/vendor/MERMAID_LICENSE)
- **Download Source (only network access during build):**
  - `https://cdn.jsdelivr.net/npm/mermaid@11.16.1/dist/mermaid.min.js` (3,566,058 bytes)
  - `https://cdn.jsdelivr.net/npm/mermaid@11.16.1/LICENSE` (1,073 bytes)
- **SHA-256 Checksums** (recorded in [MERMAID.sha256](web/vendor/MERMAID.sha256)):
  - `mermaid.min.js`: `18327bef70d96fb505fe7287d9f6a7362ebf07ff6576ddfaffb1a06f3e1a2954`
  - `MERMAID_LICENSE`: `ec9fb67dcb25eccc416ed56e1aab819222c805a2a4bfe4cb19e7556bf2ffde80`
- **Security Advisory Check (2026-12-22):** Checked Mermaid 2025–2026 GitHub Security Advisories / CVEs. `11.16.1` includes patches for `CVE-2026-71437` / `GHSA-3rrr-jr9j-h3q3` (architecture diagram prototype pollution, fixed in `11.16.1`), `CVE-2026-71438` / `GHSA-c4c3-pg64-4m4v` (config helper prototype pollution, fixed in `11.16.1`), and `CVE-2026-41148` / `CVE-2026-41149` / `CVE-2026-41159` (CSS/HTML injection in `classDef`/config, fixed in `11.15.0`). In addition, Vyom enforces `securityLevel: "strict"` and renders the resulting SVG solely inside `<img src="data:image/svg+xml;base64,...">`.

---

## 3. Required Tests & Planted-Bug Proofs (`runtime/test_serve.py`)

Suite command: `XLM_SKIP_BUILD=1 XLM_REQUIRE_BROWSER=1 .venv/bin/python -m unittest -v runtime/test_serve.py`  
Result: **8/8 PASS in 4.68 s** (budget ≤ 75 s; tested under `xlm_asan` + `xlm` + headless Chromium `chrome-headless-shell`).

| # | Test | Planted Bug | Observed Failure Against Planted Bug | Restored Result |
|---|---|---|---|---|
| 1 | `test_01_fail_closed_access` | Made `serve_ct_token_equal()` return `true` unconditionally in `serve.c` | `FAIL: AssertionError: 200 != 401` | **PASS** |
| 2 | `test_02_input_limits` | Raised `SERVE_MAX_MESSAGES` from `32U` to `64U` in `serve.c` | `FAIL: AssertionError: 200 != 400` (33 messages accepted) | **PASS** |
| 3 | `test_03_prompt_parity_55_histories` | Omitted trailing `\n` after `<\|assistant\|>` in `serve_build_prompt()` | `FAIL: AssertionError: 12 != 13` (prompt ID mismatch) | **PASS** (55/55 histories exact ID match + live server parity) |
| 4 | `test_04_calc_results_not_trusted` | Replaced `calc_expr` with client-supplied `"result"` value in `jp_parse_calc_piece()` | `FAIL: AssertionError: Lists differ: [...57,57,57,57,57,57...] != [...54,42,55...]` | **PASS** |
| 5 | `test_05_memory_dropping_and_413` | Forced `*out_dropped = 0U` in `serve_build_prompt()` | `FAIL: AssertionError: 'dropped: 0' != 'dropped: 2'` | **PASS** |
| 6 | `test_06_streaming_and_stop` | Ignored `serve_client_disconnected()` and failed `serve_send_all()` during SSE loop | `FAIL: AssertionError: 1.43297... not less than 0.5 : Server did not stop generation promptly on disconnect (1.433s)` | **PASS** (disconnect aborts immediately; calc & calc_loop order verified) |
| 7 | `test_07_static_integrity_and_headers` | Removed `X-Frame-Options: DENY` from `SERVE_SEC_HEADERS` in `serve.c` | `FAIL: AssertionError: None != 'DENY' : static_/: bad X-Frame-Options` | **PASS** (`embed_assets.py --check` exit 0; all 4 assets SHA-256 verified) |
| 8 | `test_08_page_safety` | Inlined SVG via `DOMParser` + `importNode` in `app.js` (bypassing static `innerHTML` checks) and rebuilt embedded assets | `FAIL: AssertionError: 1 != 0 : Inline <script> reached chat DOM!` (caught live in headless Chromium) | **PASS** (zero XSS execution, zero `<script>`/`<svg>` in DOM, both malicious SVG & Mermaid drawn as `<img>` with `naturalWidth > 0`) |

### Existing Runtime Regression & Parity Suite (`runtime/test_runtime.py`)
- **22/22 PASS** (including `test_01_numpy_vs_mlx_cpu` max abs diff `4.888e-06`, and all four frozen parity suites against `xlm_preW3`, `xlm_preW4`, `xlm_preW5`, and `xlm_preW6` confirming byte-identical CLI behavior).

### ASan/UBSan Fuzzing (`runtime/fuzz.py`)
- Added 14 W8 HTTP & JSON parser fuzz families (`--serve-cases`) to [fuzz.py](fuzz.py) driving `xlm_asan --serve-fuzz-http` and `xlm_asan --serve-fuzz-json`.
- Executed **4,400 cases** (`4,000` W8 HTTP+JSON cases + `400` legacy file/CLI/q4/chat/calc cases, seed `20261220`, 8 workers, 12.49 s, 352.23 cases/s):
  - `crashes=0`, `sanitizer_reports=0`, `timeouts=0`, `validation_bypasses=0`, `status="PASS"`.

---

## 4. Measured Performance (64-Token Prompt over HTTP/SSE)

Measured on this Mac using the full D6 architecture (`dim=768, L=12, H=12, ffn=2048, vocab=32768, max_seq=1024`, `group_size=64`) served by `runtime/xlm --serve` with an exact **64-token prompt** (`done.prompt_tokens == 64`), `--max-new 32` (`done.generated_tokens == 32`), 1 warmup + 5 measured HTTP/SSE requests per configuration:

- **Host:** `macOS-27.3-arm64`, CPU: `Apple M6` (12 logical CPUs)

| Quant | Threads | TTFT median (ms) | TTFT min / max (ms) | Decode tok/s median | Decode tok/s min / max |
|---|---:|---:|---:|---:|---:|
| `q8` | 1 | 360.25 | 359.51 / 383.82 | 133.80 | 131.78 / 134.94 |
| `q8` | 4 | 215.08 | 210.70 / 249.13 | 241.07 | 201.92 / 247.27 |
| `q8` | 8 | 239.21 | 221.54 / 281.38 | 205.46 | 163.55 / 217.20 |
| `q4` | 1 | 421.05 | 417.61 / 504.90 | 117.29 | 107.33 / 119.57 |
| `q4` | 4 | 253.10 | 236.99 / 295.71 | 215.24 | 182.07 / 221.46 |
| `q4` | 8 | 237.65 | 233.34 / 240.86 | 217.39 | 212.27 / 219.36 |

- **x86-64 Linux & Windows CI runners:** Not measured in this local build because `.github/workflows/runtime-x86.yml` is outside this contract's Files table and pushing to GitHub requires explicit approval. Cross-compiled `runtime/xlm_x86_avx2` builds warning-free locally; real Linux/Windows x86-64 numbers will be recorded once CI runs.

---

## 5. Visual Review Screenshots (Kept for Review, Not Committed)

Captured live from `runtime/xlm --serve` in headless Chromium (`chrome-headless-shell`) and visually inspected (0 horizontal overflow across all 6 views; SVG, Mermaid flowchart, calculator chip, memory banner, keyboard focus ring, and theme pills verified):
- `<review-captures>/scratch/screenshots/vyom_desktop_1440x900_light.png`
- `<review-captures>/scratch/screenshots/vyom_mobile_390x844_light.png`
- `<review-captures>/scratch/screenshots/vyom_desktop_1440x900_dark.png`
- `<review-captures>/scratch/screenshots/vyom_mobile_390x844_dark.png`
- `<review-captures>/scratch/screenshots/vyom_desktop_1440x900_high-contrast.png`
- `<review-captures>/scratch/screenshots/vyom_mobile_390x844_high-contrast.png`

---

## 6. Deviations from the Contract

1. **CI workflow file untouched:** `.github/workflows/runtime-x86.yml` was not modified to strictly obey Rule (1) (edit only files assigned by the contract's Files table). Adding `embed_assets.py --check`, `test_serve.py`, and `--serve-cases` to Linux/Windows CI (plus collecting x86 CI TTFT/tok/s measurements) remains a follow-up step for the workflow owner.
2. **Build scripts updated alongside `serve.c`:** `runtime/Makefile` and `runtime/build_windows.bat` were updated to compile `serve.c` with `xlm.c`, track `serve.h` and `web_assets.h`, and link Windows Winsock/BCrypt/Shell/Advapi32 libraries.
3. **Standalone test/fuzz CLI flags:** Added `--serve-prompt-ids`, `--serve-max-seq`, `--serve-fuzz-http`, and `--serve-fuzz-json` to `xlm.c` so `test_serve.py` and `fuzz.py` exercise the exact C HTTP/JSON parsers and multi-turn prompt builder directly under ASan/UBSan.

---

## 7. OPEN QUESTIONS

1. **`{"calc": expr, "result": "..."}` vs. rejecting unknown calc keys:** The Behavior section states an assistant calc piece is `{"calc": "<expr>"}` with unknown keys rejected (400), while Required Test 4 requires that *"a history whose calc piece carries a planted result has it ignored, and the prompt matches a recomputed render."* **Conservative decision:** `serve.c` accepts an optional string key `"result"` on a calc piece, discards its value immediately, and always recomputes via `calc_eval_len()`; every other key besides `"calc"` and `"result"` (including `"train"` or arbitrary keys) is rejected with `400`. Please confirm whether `"result"` should stay explicitly ignored or be rejected with `400` instead.
2. **Exact HTTP status codes for oversized line / headers / body / missing `Content-Length`:** The spec requires exact status codes for oversized body, header, and line without naming each code explicitly. **Conservative decision:** oversized request line (> 8 KiB) → `414`, oversized headers (> 16 KiB or > 64 headers) → `431`, oversized body (> 64 KiB) or oversize newest user turn → `413`, missing `Content-Length` on `POST /api/chat` → `411`, `Transfer-Encoding` present → `400`, wrong method (including `OPTIONS` preflight) → `405`.
3. **Context limit when `model.max_seq != 1024`:** The spec specifies dropping oldest exchanges when `prompt + max_new > 1,024`. **Conservative decision:** use `effective_ctx = min(model.max_seq, 1024)` so `1024`-context models enforce the exact `1,024`-token budget and smaller test/dev models cannot overflow their KV cache.
4. **Definition of `done.generated_tokens` and `done.tokens_per_s` when stopping on `<|eos|>`:** **Conservative decision:** `generated_tokens` reports total model sampling steps (`model_steps`, matching `xlm.c` CLI), and `tokens_per_s` reports cached decode throughput `(model_steps - 1) / (t_end - t_first)` (or `1 / last_step_s` when `model_steps == 1`).
5. **Mermaid `htmlLabels: false`:** **Conservative decision:** configured `htmlLabels: false` alongside `securityLevel: "strict"` and `startOnLoad: false` so Mermaid emits pure SVG `<text>` elements rather than `<foreignObject>` HTML nodes, ensuring reliable rendering inside `<img src="data:image/svg+xml;base64,...">` across all browsers without requiring HTML inside SVG images.
6. **Optional sampling flags (`--temp`, `--top-p`, `--seed`) on `--serve`:** **Conservative decision:** kept `--temp 0` (greedy) as the default for deterministic behavior, while permitting explicit `--temp`, `--top-p`, and `--seed` alongside `--serve` (rejecting all incompatible CLI generation flags).

---

## Revision 1 (2026-12-22): Gate G6 Fixes (H1, M1, M2)

**Date:** 2026-12-22 22:25 IST  
Addressed all three findings from the gate G6 attack (`contracts/W8_student_app.md` Revision 1).

### 1. Fixes Implemented

- **H1 — Sandboxed opaque-origin Mermaid iframe:**
  - Removed `<script src="/vendor/mermaid.min.js" defer></script>` from [index.html](web/index.html) and removed all `window.mermaid` usage from [app.js](web/app.js). The token-holding main page never loads or executes `mermaid.min.js`.
  - Added dedicated static assets [mermaid_frame.html](web/mermaid_frame.html) (served at `GET /mermaid-frame.html`) and [mermaid_frame.js](web/mermaid_frame.js) (served at `GET /mermaid-frame.js`), embedded in [web_assets.h](web_assets.h).
  - [app.js](web/app.js) mounts a hidden offscreen iframe (`class="mermaid-sandbox"` in [app.css](web/app.css)) with strictly `sandbox="allow-scripts"` (never `allow-same-origin`), communicates via `postMessage`, validates both `ev.source === mermaidFrame.contentWindow` and `ev.origin === "null"`, enforces a 5 s render timeout (recycling the iframe on timeout), and renders the returned SVG strictly via `<img src="data:image/svg+xml;base64,...">` (or shows `"Couldn't draw this diagram"` + source code on error/timeout).
  - Updated [serve.c](serve.c): main responses carry `frame-src 'self'` (keeping `frame-ancestors 'none'` and `X-Frame-Options: DENY`), while `GET /mermaid-frame.html` carries its own strict port-scoped CSP (`default-src 'none'; script-src http://127.0.0.1:PORT http://localhost:PORT; style-src 'none'; img-src 'none'; connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'`) and `X-Frame-Options: SAMEORIGIN`.

- **M1 — Hostile Mermaid tests & Windows browser discovery ([test_serve.py](test_serve.py)):**
  - Extended `test_08_page_safety` to install a top-window `securitypolicyviolation` listener before page load (`Page.addScriptToEvaluateOnNewDocument`) and feed hostile Mermaid diagrams containing `<img src=x onerror=...>`, `<script>...</script>`, `<a href="javascript:...">`, `click A "javascript:..."`, a hostile `sequenceDiagram` label, and a syntax-broken Mermaid diagram (verifying `"Couldn't draw this diagram"` fallback).
  - Asserts zero main-document CSP violations (`window.__mainCspViolations == []`), `window.mermaid === undefined`, opaque-origin `sandbox="allow-scripts"` iframe without `allow-same-origin`, zero executed handlers (`window.__xss === undefined`), and that all valid hostile diagrams still render as `<img src="data:image/svg+xml;base64,...">` with `naturalWidth > 0`.
  - Extended `_find_chromium_binary()` to locate Chrome and Edge on Windows (`%ProgramFiles%`, `%ProgramFiles(x86)%`, `%LocalAppData%` for `Google\Chrome\Application\chrome.exe` and `Microsoft\Edge\Application\msedge.exe`), keeping `XLM_REQUIRE_BROWSER=1` failing when absent.

- **M2 — Compact `runtime/web_assets.h` ([embed_assets.py](embed_assets.py), [serve.c](serve.c)):**
  - Replaced comma-separated hex byte arrays (`18,325,000+` bytes / `18.3 MB`) with chunked C string literals (`WebAssetChunk` arrays, ≤ 4,000 raw bytes per chunk — strictly below ISO C11's 4,095-byte minimum and MSVC/clang-cl's 16,380-byte C2026 limit, with C11 trigraph escaping and 3-digit octal escapes).
  - Verified with `cc -std=c11 -Wall -Wextra -Woverlength-strings -Werror -fsyntax-only runtime/serve.c` (0 warnings).
  - **New `runtime/web_assets.h` size:** **3,858,495 bytes (3.68 MiB / 3.86 MB)** for 3,584,782 raw bytes across all 6 assets — a **4.75× reduction** (7.6% overhead over raw asset bytes; ~14.5 MB saved).
  - Preserved `MERMAID.sha256` verification and `embed_assets.py --check` fail-on-diff check; `serve_send_asset()` streams chunks directly with zero runtime decoding or heap allocation.

### 2. Revision 1 Verification & Planted-Bug Proofs

| Check | Planted Bug / Pre-fix Condition | Observed Failure | Post-Fix Result |
|---|---|---|---|
| **H1 / M1 (pre-fix bug)** | Ran new `test_08_page_safety` against the pre-fix in-page Mermaid build | `FAIL: AssertionError: ... First list contains 54 additional elements ... CSP violation(s) in main document (H1): [{'directive': 'style-src-elem', 'blockedURI': 'inline', ...}, ...]` | **PASS** (0 main-document CSP violations, `window.mermaid === undefined`, 3 valid `<img>` diagrams + 1 broken fallback) |
| **H1 sandbox check** | Planted `allow-same-origin` into `iframe.setAttribute("sandbox", ...)` in `app.js` | `FAIL: test_08_page_safety — AssertionError: 'setAttribute("sandbox", "allow-scripts")' not found` | **PASS** |
| **M2 asset integrity** | Appended 1 space byte to `runtime/web/mermaid_frame.js` without regenerating `web_assets.h` | `embed_assets.py --check` exited `1` (`error: .../runtime/web_assets.h is out of date`) | **PASS** (`embed_assets.py --check` exit `0`, all 6 served assets match embedded SHA-256 in `test_07`) |

- **`runtime/test_serve.py`:** **8/8 PASS in 4.06 s** (`XLM_REQUIRE_BROWSER=1`).
- **`runtime/test_runtime.py`:** **22/22 PASS in 23.09 s** (`XLM_REQUIRE_PREW5=1`; all 4 frozen parity suites vs `xlm_preW3`–`xlm_preW6` byte-identical).
- **`security/w8_attack/attack_access.py`:** **66/66 PASS (0 failures, 0 ASan/UBSan findings)** on live `runtime/xlm_asan --serve`.
- **`runtime/fuzz.py --serve-cases 1000`:** **PASS** (1,000 cases, 0 crashes, 0 sanitizer reports, 0 timeouts, 0 validation bypasses).
- **Visual inspection:** Re-captured all 6 screenshots (`1440x900` and `390x844` × Light, Dark, High Contrast; 0 horizontal overflow) and visually confirmed Mermaid renders sharply through the sandboxed opaque-origin iframe.

### 3. Revision 1 OPEN QUESTIONS

1. **Iframe `script-src` origin expression vs. `'self'`:** Inside a `sandbox="allow-scripts"` iframe without `allow-same-origin`, the document's origin is opaque (`"null"`), so CSP `script-src 'self'` blocks `<script src="/vendor/mermaid.min.js">`. **Conservative decision:** `/mermaid-frame.html` serves a port-scoped CSP `script-src http://127.0.0.1:<PORT> http://localhost:<PORT>; style-src 'none'; img-src 'none'; connect-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'none'` with `X-Frame-Options: SAMEORIGIN`, while the main page adds `frame-src 'self'` (keeping `frame-ancestors 'none'` and `X-Frame-Options: DENY`). Please confirm this CSP split is acceptable for gate G6.
2. **Iframe `style-src 'none'` vs. `'unsafe-inline'`:** **Conservative decision:** kept `style-src 'none'` inside `/mermaid-frame.html` (zero `'unsafe-inline'` anywhere in the app). Visually verified in Chromium that Mermaid flowcharts and sequence diagrams still render crisply inside `<img src="data:image/svg+xml;base64,...">`, because the SVG's embedded `<style>` takes effect inside the isolated `<img>` document.
3. **Chunk size (4,000 bytes) in `web_assets.h`:** **Conservative decision:** split embedded string literals into ≤ 4,000-byte chunks (`WebAssetChunk`) so `serve.c` passes even `-Woverlength-strings -Werror` (ISO C11's 4,095-byte minimum) as well as MSVC's 16,380-byte C2026 limit, bringing `runtime/web_assets.h` to 3,858,495 bytes (3.68 MiB).

