# Security Protocol (S1)

**Requested by Himank on 2026-12-20.** This protocol covers the model, its data, its code, the machine that builds it, and any future way of serving it. Every chunk follows it, and the gates at the end decide when work may move forward.

**A limit, stated honestly:** no protocol makes a system safe from *every* attack. This one removes the realistic attack paths for a local model, makes tampering detectable, and blocks the riskiest step (putting the model on a network) until specific defenses exist.

## 1. Threat model

| Asset | Who might attack it | How |
|---|---|---|
| Dev machine and secrets | Malicious packages or downloads | Code that runs at install or load time, or stolen credentials |
| Training data | Whoever publishes a dataset, or anyone who plants web pages | Poisoning: planted text or backdoor triggers, plus copyrighted content and personal data |
| Weights and checkpoints | Anyone who handles the files | Tampering: a modified model file, or a malformed file that crashes the runtime or makes it read memory it shouldn't |
| C runtime | A malicious model file or input | Memory-safety bugs, or memory exhaustion via header sizes |
| Eval and scoring code | Model-written code, or eval items from someone else | Running untrusted code on the dev machine |
| A future served model (web or API) | Bots, scanners, and abusive users | Denial of service, scraping, misuse with prompts that push the model into harmful or wrong output, data leaks |

**Out of scope until it exists:** a networked service. Section 7 must be fully in place before one is built.

## 2. Principles

1. **Offline by default.** The model and runtime have no network code. Network access is allowed only for pinned, checksum-verified downloads in the data pipeline.
2. **Fail closed.** On any failed check (TLS, checksum, size, signature, or header bounds), stop and report. Never fall back to "continue anyway".
3. **Verify everything that crosses a boundary.** Downloads, model files, eval items, and any input to the runtime.
4. **No secrets.** The project needs no credentials; Stack-Edu reads anonymously (D8). If a secret is ever needed, it lives in the environment, never in the repo, logs, or a URL.
5. **Least privilege.** Each chunk writes only to its own folder. Packages go into `.venv` only.

## 3. Supply chain (packages and datasets)

| Control | Status |
|---|---|
| Pinned versions in `requirements.txt`, installed with `--exclude-newer` set 7 days back, into `.venv` only | In place |
| **Pin package hashes**: `requirements.lock` (14 packages, 386 SHA-256 hashes covering every published file of each pinned version), installed with `uv pip install --require-hashes -r requirements.lock`, so a swapped wheel fails to install | **Done** (S1-A, 2026-12-20). An offline install into a fresh venv matched `requirements.txt` exactly, and a lock with altered numpy hashes was refused (exit 1, hash mismatch). |
| Datasets pinned by revision and SHA-256 per file. Size and hash checked after download, and a mismatch stops the run. | In place (contract D1) |
| TLS verification always on (`cafile=/etc/ssl/cert.pem`). Disabling it is forbidden. | In place (contract D1) |
| **No pickle anywhere**: no `pickle.load`, `torch.load` on files we didn't create, or `np.load(..., allow_pickle=True)`. Weights use `.xlm` (W1) or `.safetensors`. | Policy, enforced at review |
| Never pipe a download into a shell. Never run a downloaded script. | Policy |

## 4. Data integrity and poisoning (C1 and C4)

| Control | Status |
|---|---|
| Provenance manifest: source, revision, file hashes, license, and counts at every step | In place (D1, step 7) |
| Validation split frozen first, plus decontamination against the eval bank | In place (D1) |
| Personal-data scrub (emails, phones, public IPs), with counts and samples | In place (D1, step 5) |
| Exact and near-duplicate removal, which also blunts repeated planted text | In place (D1, step 3) |
| **Poisoning scan** (`security/poison_scan.py`): token 13-grams found in 20 or more distinct documents, with exact counts, sources, and decoded text (overlapping hits merged into passages, top 200), plus per-document repetition and rare-character rates (p50, p99, max per source, top 50 documents). It scans C4's shards, the exact training tokens, first pass only. Output is `poison_scan.json` and `poison_scan.md`. Rook and Himank review the list; the scan gives no verdict. | **Built 2026-12-20** (S1-B). 3 tests pass, and 2 planted bugs are caught. 200M tokens scan in 201 s with 6.9 GB peak memory, so about 37 min is estimated for 2.2B. It runs after C4 and is reviewed before C6 (gate G3, D14). |
| Spot-check 10 random documents per source before training | In place (D1 report) |

## 5. Weights and checkpoints (C6, C8)

| Control | Status |
|---|---|
| Every checkpoint written with a `SHA256SUMS` sidecar. On resume, the hash is verified before loading, and a mismatch stops the run. Token shards are also hash-checked against their manifest before training. | **Done** (S1-C, `train/checkpoint.py` and `train/shards.py`; tested 2026-12-20) |
| Only our own formats are loaded (`.xlm`, `.safetensors`). Nothing executable is ever deserialized. | Policy |
| Checkpoints, data, and secrets stay out of git (`.gitignore`: `.venv/`, `data/`, `runs/`, weights (`*.safetensors`, `*.xlm`, `*.vocab`, `*.npz`), `logs/`, runtime binaries, secret-file patterns, `.DS_Store`) | **Done** (S1-D, 2026-12-20). Written ahead of `git init` and checked in a throwaway repo: all 20 generated or private sample paths ignored, all 17 source and doc paths kept. A pre-push secret scan is still part of G5. |

## 6. C runtime (C7)

| Control | Status |
|---|---|
| Malformed files (truncated, bad magic, size mismatch, NaN weights) exit non-zero cleanly. Tested under ASan and UBSan. | In place (W1 test 6, verified by Rook) |
| Overflow-checked size math | In place |
| **Hard upper limits on header fields** before any memory is allocated (for example `dim ≤ 8192`, `n_layers ≤ 128`, `vocab_size ≤ 262144`, `max_seq ≤ 32768`), so a hostile file can't force huge allocations | **Done** (S1-E, W2, verified 2026-12-20). Limits: dim 8192, layers 128, heads 256, ffn 65536, vocab 262144, max_seq 32768, q8 group 1–4096, plus overflow and NaN/inf guards, enforced before allocation. In Rook's own probe, 3 oversized-header files were refused at 1.4 MB peak memory. |
| **Fuzzing**: a mutation fuzzer that feeds 100k randomly corrupted `.xlm` and `.vocab` files to the ASan build, which must show 0 crashes and 0 sanitizer reports | **Done** (S1-F, `runtime/fuzz.py`). 0 crashes, sanitizer reports, or timeouts in 120,000 agent cases, 20,000 fresh-seed cases, and 3,000 cases from an independent mutator (side-session verification). |
| Cap `--steps` and the number of prompt tokens at `max_seq`, and reject non-numeric or out-of-range command-line values | Check during S1-F |
| Optional `--sha256 <hex>`: refuse to load a file whose hash doesn't match | **Done** (S1-E). Rook's probe: the correct hash gives exit 0, and a wrong hash gives exit 1 with "SHA-256 mismatch". |
| **Don't auto-discover vocab files.** The runtime currently loads any `<model>.vocab` it finds next to the model file (found 2026-12-20 when a stale sidecar was picked up). A planted or stale vocab file silently changes the decoded text. Fix: require `--vocab` explicitly, or check the vocab hash recorded at export. | **Done** (S1-E). `.vocab` is never auto-discovered, `export_xlm(..., vocab_sha256=...)` binds the vocab in header bytes 48–79 (all-zero means no hash recorded), and a mismatch is refused. Rook's probe: a planted `<model>.vocab` was ignored. |
| No network, `exec`, or file writes in the runtime, except `--dump-logits` | In place; checked at review |

## 7. Eval and code execution (C3, C9)

| Control | Status |
|---|---|
| `eval/verify_refs.py` runs reference code with plain `exec()`. That's acceptable **only** because we wrote the references ourselves. | In place, limit noted |
| **Model-written code is never run unsandboxed.** Scoring the coding items in C9 runs code in a separate process with: no network, a temporary empty working directory, CPU and memory limits (`resource.setrlimit`), a 5 s wall-clock timeout, and a minimal environment with no secrets. Regex filters don't count as a sandbox. | **To do** (S1-G, a requirement on C9) |

## 8. Distribution (only if the model is shared)

| Control | Status |
|---|---|
| A release bundle with `SHA256SUMS`, signed with `ssh-keygen -Y sign` (already on the Mac, nothing to install). Publish the public key separately, so users can verify the file wasn't altered. | **To do** (S1-H, at first release) |
| A model card covering intended use, known limits (D4), license terms (D9: no commercial use; share-alike), and the data's licenses and credits | **To do** (S1-H) |

## 9. Serving gate: required before ANY network exposure (web page, API, bot)

None of this exists, and nothing may be exposed until all of it does and a security review passes:

1. **Bind to localhost by default.** A local server requires a non-empty token generated at each launch, plus `Host` and `Origin` header checks.
2. **Authentication for anything that isn't local.** API keys or sign-in. No anonymous public endpoint.
3. **Rate limits per authenticated key.** Never rely on the client-supplied `X-Forwarded-For` header alone. Separate limits on requests per minute and tokens per day.
4. **Hard caps:** request body size, prompt tokens, `max_tokens` per reply, concurrent requests, and a timeout per request. This is the main defense against denial of service.
5. **Bot defense:** authentication plus rate limits come first. Then add per-IP connection limits at the reverse proxy, and block automated sign-up if accounts exist.
6. **HTTPS only**, via a reverse proxy. Security headers are set and CORS is restricted to known origins.
7. **No tools on the served model.** Prompts that try to manipulate it can only produce text.
8. **Logging without personal data:** request metadata only (key ID, sizes, timing), never full prompts by default. Logs rotate, and nothing secret is ever logged.
9. **Output safety:** a basic input and output filter for clearly harmful requests, plus a visible notice that answers may be wrong. **Confirmed (D12): C8 instruction tuning includes refusal examples** (see section 13).
10. **Pre-exposure review:** `/security-review`, plus a two-track CCR Literal review of the serving code, plus a load test of the caps.

## 10. Gates

Each gate must pass before work moves on. Rook runs the checks and records the results in `PROJECT_NOTES.md`.

| Gate | Before | Checks |
|---|---|---|
| G1 | Starting the C1 download | D1 confirmed; pinned hashes; TLS verification on; cap set |
| G2 | Starting C4 (tokenizing) | D1 output verified; personal-data samples reviewed |
| G3 | Starting C6 (pretraining) | Poisoning scan of C4's shards reviewed by Rook and Himank (S1-B, D14); hash-pinned dependencies (S1-A); checkpoint hashing in place (S1-C); `.gitignore` written if git exists (S1-D) |
| G4 | Any C9 eval that runs model code | **Not applicable (D30, 2026-12-21).** The sandbox is built and verified but deliberately unwired, because no eval item runs model-written code. This row reopens if one ever does. |
| G5 | Sharing the model with anyone | Runtime header limits and `--sha256` (S1-E); fuzzing clean (S1-F); signed release and model card (S1-H); `/security-review` passes |
| G6 | Any network exposure | All of section 9, plus a pre-exposure review |

## 11. Incident response

If tampering, poisoning, a leaked secret, or a runtime crash on untrusted input is suspected:
1. Stop affected jobs, using only handles we started.
2. Quarantine the artifact by moving it to `quarantine/`, never deleting it.
3. Re-verify every hash against the manifests.
4. Roll back to the last checkpoint that passes verification.
5. Rotate any exposed secret.
6. Record what happened, the cause, and the fix in `PROJECT_NOTES.md` and `CHANGELOG.md`.

## 13. Refusal training (C8, D12)

- **What:** the instruction-tuning data includes examples where the model declines clearly harmful requests briefly and without lecturing.
- **Balance:** the same data includes **look-alike harmless requests**, such as chemistry lab safety, how encryption works, or a history question about weapons, answered normally. Without these, a small model learns to refuse ordinary coursework questions.
- **Measured, not assumed:** C9 reports two rates on held-out prompts the model never trained on. The **refusal rate** on harmful prompts should be high, and the **over-refusal rate** on harmless look-alikes should be low.
- **Still open at C8 time:** the exact categories, the share of the instruction data, and the held-out prompt sets. These come to Himank as a C8 proposal.
- **Limit:** a 110M model's refusals are shallow and can be talked around. Refusal training doesn't replace the serving controls in section 9.

## 12. Action items

| ID | Action | Owner | Gate |
|---|---|---|---|
| S1-A | Hash-pinned lockfile, installed with `--require-hashes`. **Done 2026-12-20** | Rook | G3 |
| S1-B | Poisoning scan (repeated n-grams, anomaly report). **Done 2026-12-20**: run on the C4 shards, essay-mill ads removed (D27), rescanned clean, reviewed by Rook and signed off by Himank (`security/reports/c4_scan/REVIEW.md`) | Rook, after C4 | G3 |
| S1-C | Checkpoint `SHA256SUMS` and verification on resume. **Done 2026-12-20** (built in C6; `train/test_train.py` refuses a tampered checkpoint) | Rook, in C6 | G3 |
| S1-D | `.gitignore` for `.venv/`, `data/`, checkpoints, `logs/`, and `.DS_Store`. **Done 2026-12-20** | Rook | G3 |
| S1-E | W1 amendment: header field limits and `--sha256` (built under contract W2). **Done 2026-12-20** | Contract by Rook, built by Antigravity | G5 |
| S1-F | Fuzz harness, 100k cases, under ASan (`runtime/fuzz.py`). **Done 2026-12-20** | Antigravity, verified by Rook | G5 |
| S1-G | Code-execution sandbox for C9 | Rook | **Done 2026-12-21** |
| S1-H | Signed release and model card | Rook | G5 |
