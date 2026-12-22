# W8: Student app — local browser chat with drawn diagrams

Spec by Rook (main session), 2026-12-22, from Himank's decisions D48–D50. Runtime implementation is owned by the runtime's owner (the other session), who staffs it; Rook reviews and attacks the result before it ships, as with X1.

## Why

Two gaps against the day-one goals (D3). A student could only reach the model through a terminal command that answers one question and exits, and "design rendering" meant the model wrote diagram code that nothing ever drew. Himank chose (2026-12-22):

- **D48:** a local browser app. The program serves a private chat page that only the student's own machine can reach.
- **D51:** Mermaid is drawn by the bundled open-source Mermaid library (MIT), the one third-party component in the app; the model card names it.
- **D49:** draw SVG and Mermaid diagrams inline. Matplotlib answers are shown as code with a copy button, because drawing them means running model-written Python, and the S1-G sandbox only exists on macOS (`/usr/bin/sandbox-exec`). **No model-written code ever runs.**
- **D50:** nothing else to install. The server lives inside the existing `xlm` program, and the page is embedded in the binary.

Facts to design around, not choices: the model holds **1,024 tokens**; a median chat exchange is ~400 (sft_data REPORT: median 408), so roughly the last two exchanges fit. 38.7% of fine-tuning conversations are multi-turn (up to 6 user turns), so follow-ups are in-distribution.

## Files

| Path | Owner | What |
|---|---|---|
| `runtime/xlm.c` (+ any split-out `runtime/serve.c`, `runtime/serve.h`) | runtime owner | `--serve` mode, HTTP/1.1 subset, JSON parser, multi-turn prompt builder |
| `runtime/web/index.html`, `app.js`, `app.css` | runtime owner | the page |
| `runtime/web/vendor/mermaid.min.js`, `MERMAID_LICENSE`, `MERMAID.sha256` | runtime owner | pinned third-party renderer (MIT) |
| `runtime/embed_assets.py` → `runtime/web_assets.h` (committed) | runtime owner | assets as byte arrays + SHA-256; CI regenerates and **fails on any diff** |
| `runtime/test_serve.py` | runtime owner | required tests below |
| `runtime/REPORT_W8.md` | runtime owner | measured results |
| Off limits | — | `train/`, `sft_data/`, `evaluate/`, `data/`, `runs/`, the running trainer, `eval/` |

## Behavior (exact; tests code against this)

**Launch.** `xlm --serve MODEL.xlm --vocab VOCAB [--sha256 HEX] [--port N] [--max-new N] [--threads K] [--open]`
- Binds **127.0.0.1 only**. No flag can change the address. `--port 0` (default) lets the OS choose.
- The calculator is always on (D23); the template and stop-at-`<|eos|>` behave as in `--chat --stop-eos --calc`.
- `--max-new` defaults to 384 and is refused above 768: every reserved token is history the model loses.
- Generates a **256-bit token** from the OS CSPRNG (`getrandom`/`arc4random_buf`/`BCryptGenRandom`). **If the CSPRNG fails, refuse to start.**
- Prints `Vyom is running at http://127.0.0.1:PORT/#t=<token>`. The token travels in the URL **fragment**, which browsers never send to servers; it never appears in a query string.
- `--open` must not put the token in another process's argv, which other local users can read. Write a launch file with owner-only permissions in the per-user temp directory that redirects to the URL, open **that file path**, and delete it on the first authenticated request or at exit. Use fixed argv (`open` / `xdg-open` / `ShellExecuteW`), never a shell string.

**Every request**
- `Host` must be exactly `127.0.0.1:PORT` or `localhost:PORT`, else **403**. This is the DNS-rebinding defense.
- Limits: request line ≤ 8 KiB, headers ≤ 16 KiB and ≤ 64 of them, body ≤ 64 KiB, 10 s read timeout, 10 s write stall timeout, `Connection: close`. One request at a time (single-threaded accept loop); others wait in the backlog.
- Headers on every response: `Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`. **Never** any CORS header.
- Logs show the method, path, and status only. **Never message content and never the token.** Students' questions stay off disk.

**Static** `GET /`, `/app.js`, `/app.css`, `/vendor/mermaid.min.js`: served from the embedded arrays with no token, since they hold no secrets. Anything else is 404.

**`POST /api/chat`**
- Requires `X-Vyom-Token`, compared in constant time; **401** if absent or wrong. A token anywhere else (query, body, cookie) does not count. The custom header also forces a CORS preflight, which the server never approves.
- `Origin` must be `http://127.0.0.1:PORT` or `http://localhost:PORT`. **403** if missing or anything else.
- `Content-Type: application/json`, else 415. Strict UTF-8, JSON depth ≤ 8, ≤ 32 messages, each content ≤ 16 KiB, else **400**.
- Body: `{"messages": [...]}`. Roles strictly alternate user/assistant, start with user, and **end with user**. An assistant `content` is a string or a list of strings and `{"calc": "<expr>"}`; unknown keys are rejected. Any violation is **400**, never silently repaired.
- **Prompt:** exactly `train/sft/template.py` `render()` applied to the history, followed by `<|user|> \n {text} \n <|assistant|> \n`. Each message is encoded **separately** with allow_special=False, so typing `<|assistant|>` stays text. **Calculator results in the history are recomputed by the runtime's calc, never taken from the request,** so a page cannot plant a fake result.
- **Memory:** if prompt + max-new > 1,024, drop the **oldest whole exchanges** (user+assistant pairs) until it fits. Never split an exchange; always keep the newest user message. If that message plus max-new alone does not fit, return **413** with a plain message. Report how many exchanges were dropped.
- **Response:** `text/event-stream`, flushed per token. Events:
  - `token` {text}
  - `calc` {expr, result}: emitted when the tool answers
  - `done` {ended: eos|max_new|max_seq|calc_loop, prompt_tokens, generated_tokens, dropped_exchanges, ms_to_first_token, tokens_per_s}
  - `error` {message}
- Generation stops when the client disconnects (a failed write ends it), so the page's Stop button frees the model at once.

**The page** (model output is untrusted input, always)
- Model text reaches the DOM **only through `textContent`**, never `innerHTML`. A minimal formatter (paragraphs, fenced code blocks) builds nodes with DOM APIs.
- **SVG** (a ```svg fence, or a bare `<svg …>…</svg>` in an answer) is shown **only as `<img src="data:image/svg+xml;base64,…">`**. In an image, scripts, event handlers, and external fetches never run. It is never inlined into the DOM. Cap: 256 KiB.
- **Mermaid** (a ```mermaid fence) is rendered by the bundled library with `securityLevel: 'strict'` and `startOnLoad: false`, then the resulting SVG string goes through **the same `<img>` path**. Pin the version, record its SHA-256 and license, and check its published security advisories at pin time.
- If a drawing fails, show the code plus "Couldn't draw this diagram", never a blank. Every drawn diagram gets a **Show code** toggle.
- **Matplotlib/Python** fences are shown as code with **Copy** and an ⓘ that says Vyom doesn't run code, and to run it in Python to see the chart.
- **Calculator calls** are shown inline as `Calculator: 9.81*2.5/2 = 12.2625`. The student must be able to check the *expression*, not just trust the number (D41).
- When `dropped_exchanges > 0`, show "Earlier messages are no longer in Vyom's memory", with an ⓘ explaining the 1,024-token limit.
- The token is read from `location.hash`, kept in memory, sent only as `X-Vyom-Token`, and removed from the address bar at once with `history.replaceState`.
- Controls: New chat (no `window.confirm`), Stop, Copy on each answer. Short copy with detail in ⓘ infoboxes, American English. Light, Dark, and High Contrast; visible keyboard focus; empty, loading, and error states. Zero network requests beyond the local server (the CSP enforces it). System fonts.

## Required tests (`runtime/test_serve.py`, ≤ 75 s, stdlib `unittest`, Linux + Windows + macOS CI)

Each must be shown failing against a planted bug before it counts.

1. **Fail-closed access:** no token → 401; wrong token → 401; correct token only in the query string → 401; wrong `Host` → 403; missing or foreign `Origin` → 403; wrong content type → 415.
2. **Input limits:** oversized body, header, and line; malformed JSON; bad UTF-8; JSON depth 9; 33 messages; a history ending in assistant; unknown calc key: each gets its exact status code, and the server stays up and serves the next request.
3. **Prompt parity:** for ≥ 50 committed synthetic histories (multi-turn, with calc pieces, with role strings typed as text), the server's prompt ids equal Python `render()` + the inference suffix, **id for id**. The fixture must work in a clean clone; `sft_data/*.jsonl` is gitignored.
4. **Calc results not trusted:** a history whose calc piece carries a planted result has it ignored, and the prompt matches a recomputed render.
5. **Memory:** the oldest whole pairs are dropped and the count is reported; the newest user turn is always kept; an oversize newest turn gets 413.
6. **Streaming and stop:** events arrive in order and end with `done`; disconnecting mid-generation ends generation (no further writes, and the next request is served at once).
7. **Static integrity:** served bytes match the embedded SHA-256 values, and every response carries the full header set above.
8. **Page safety** (driven in a real browser, at least once before ship): answers containing `<script>`, `<img onerror>`, and an SVG with `<script>` plus `onload` run nothing, and the SVG still draws as an image.

Plus: the HTTP and JSON parsers join `runtime/fuzz.py` under ASan/UBSan on Linux CI, with zero findings.

## Deliverables

Code; tests green on all three CI platforms; `REPORT_W8.md` with **measured** time to first token and tokens per second on the x86 CI runners and this Mac (the 64-token-prompt definition, threads stated); planted-bug evidence for each required test; and screenshots at 1440×900 and 390×844 in Light, Dark, and High Contrast, kept for review and **not committed**.

## Gate

This is network exposure, so it is **gate G6**: the hosting controls above are built, tested, and attacked by Rook before any release ships `--serve`. SECURITY.md's "Hosting controls: not built" row moves only when that's done.

## Process rules

No network access during the build except to fetch the pinned Mermaid release. Never touch the training run or its files. No new dependencies in the shipped binary. A question the spec doesn't answer goes back to the spec's author, never guessed.

## Revision 1 (2026-12-22): fixes from the gate G6 attack

The G6 attack (CHANGELOG, "Gate G6 attack"; scripts in `security/w8_attack/`, read-only for you) found one High and two
Mediums. Fix all three. Same file ownership, same rules, same report (`runtime/REPORT_W8.md`, add a "Revision 1" section).

**H1: Mermaid must never touch the page that holds the token.** Today `mermaid.render` inserts model-written label
markup into the live document while measuring, and only the CSP stops an `<img onerror>` label from running.
- Render Mermaid in a sandboxed iframe with an opaque origin: `sandbox="allow-scripts"` and **never** `allow-same-origin`.
  Serve the iframe as its own static asset (no token, its own strict CSP) that loads `/vendor/mermaid.min.js`.
- The page sends the Mermaid source by `postMessage` and receives the SVG string back. Validate the message source
  (the iframe's `contentWindow`), and because the origin is opaque, check `event.origin === "null"`. Show the result
  exactly as now: `<img src="data:image/svg+xml…">`. A timeout or error shows the code as text.
- The main page must no longer load or execute `mermaid.min.js` at all.

**M1: test 8 must be able to catch H1.**
- Add hostile Mermaid cases: labels with `<img src=x onerror=…>`, `<script>`, `javascript:` links, and a
  `click` directive. Assert **zero CSP violations in the main document** and no executed handler, and that the diagram
  still renders as an `<img>`.
- Show the new case **failing** against the current (pre-fix) in-page Mermaid, then passing after the fix.
- Find Chrome on Windows too (`%ProgramFiles%\Google\Chrome\Application\chrome.exe`, the x86 variant, and Edge
  `msedge.exe`). Keep the `XLM_REQUIRE_BROWSER=1` switch, which makes a missing browser a failure, not a skip.

**M2: `runtime/web_assets.h` must not cost ~18 MB of git history per Mermaid update.** It is 18.3 MB for 4.1 MB of
assets. Emit compact string literals instead of comma-separated decimal bytes (or an equivalent encoding), split as
needed to stay within each compiler's string-literal limits (clang, gcc, and clang-cl/MSVC), keeping the SHA-256 check in
`embed_assets.py --check`. Report the new size.

All existing tests must still pass, and the CLI must stay byte-identical (test_runtime's frozen-parity tests).
