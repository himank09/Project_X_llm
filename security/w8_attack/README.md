# W8 gate-G6 attack scripts (Rook)

Re-run after any change to `runtime/serve.c` or `runtime/web/`. Both need a server state dir `S` holding
`real.vocab` (export of `data/shards/tokenizer.json`) and, for the access attack, `server.out` from a running
`runtime/xlm_asan --serve ... > $S/server.out`.

- `attack_access.py S` — 66 raw-socket requests: token, Host (DNS rebinding), Origin, content type, preflight,
  static paths, request framing and smuggling, read timeout. Expect 0 failures.
- `attack_prompt.py S` — prompt parity against `train/sft/template.py` on the real tokenizer with hostile content,
  planted calculator result, and 21 malformed bodies under ASan. Expect 0 failures.

The page attack (hostile model output streamed into the real page in a browser) is described in CHANGELOG
2026-12-22, finding H1. It is not scripted here: it needs a browser.
