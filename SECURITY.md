# Security

This is how I keep this project safe, from the moment data is downloaded to the moment someone runs the model. It's
written as a workflow: each stage lists what I protect against and what I do about it, and each stage has a gate that
must pass before the next one starts.

No security process makes a system safe from every attack. What this one does is close the realistic attack paths for a
model that runs locally, make tampering detectable, and block the riskiest step (putting the model on a network) until
the right defenses exist.

## What I'm protecting, and from what

| What | Who could attack it | How |
|---|---|---|
| My machine and any secrets on it | Malicious packages or downloads | Code that runs when something is installed or loaded |
| Training data | Whoever publishes a dataset, or anyone who plants web pages | Planted text or hidden triggers, plus copyrighted content and personal data |
| Model files | Anyone who handles them | A modified model, or a malformed file built to crash the runtime |
| The C runtime | A hostile model file or input | Memory-safety bugs, or forcing it to allocate huge amounts of memory |
| Evaluation code | Code the model writes | Running untrusted code on my machine |
| A future hosted version | Bots and abusive users | Overload, scraping, misuse, and data leaks |

A hosted version doesn't exist, and the last stage below must be fully in place before one is built.

## Ground rules

1. **Offline by default.** The model and runtime contain no network code. Only the data pipeline downloads anything,
   and only from pinned, checksum-verified sources.
2. **Fail closed.** If any check fails (TLS, a checksum, a size, a signature, a header limit), the process stops and
   says why. Nothing falls back to "continue anyway".
3. **Verify everything that crosses a boundary:** downloads, model files, evaluation items, and anything the runtime
   reads.
4. **No secrets in the project.** It needs no credentials; public datasets are read anonymously. If that ever changes,
   secrets live in the environment, never in the repo, logs, or a URL.
5. **Least privilege.** Each part of the pipeline writes only to its own folder, and Python packages go only into the
   project's virtual environment.

## The workflow

### Stage 1: Dependencies and downloads

- **Every Python package is pinned by version and by hash** in `requirements.lock`, and installed with
  `--require-hashes`. A swapped or tampered package file fails to install. I tested this by altering one hash; the
  install was refused.
- **Packages must be at least 7 days old** when first pinned, so a freshly hijacked release can't slip in.
- **Every dataset file is pinned** by revision and SHA-256, and checked for size and hash after download. A mismatch
  stops the pipeline.
- **TLS verification is always on** and can't be turned off.
- **No pickle files are ever loaded** from outside the project. Weights only use `.safetensors` or the runtime's own
  `.xlm` format, neither of which can run code.
- Nothing downloaded is ever piped into a shell or run as a script.

**Gate before downloading:** sources pinned by hash, TLS on, and a download size cap set. *Passed.*

### Stage 2: Cleaning the training data

- **Provenance is recorded at every step:** source, revision, file hashes, license, and document counts.
- **The validation split is frozen first**, and the data is checked against my evaluation questions so the model can't
  train on the test.
- **Personal data is scrubbed** (emails, phone numbers, public IP addresses), with counts and samples I review.
- **Exact and near-duplicate documents are removed**, which also weakens any text that someone planted many times.
- **A poisoning scan** (`security/poison_scan.py`) looks at the exact tokens the model trains on. It lists passages
  repeated across many unrelated documents, and documents with unusual repetition or rare characters. It doesn't decide
  anything by itself: I read the list. On this data, it found essay-mill and cheating-service ads, which I removed
  before rescanning clean (`security/reports/c4_scan/REVIEW.md`).
- I spot-check 10 random documents per source before training.

**Gate before tokenizing:** the cleaned data verified, and the personal-data samples reviewed. *Passed.*

**Gate before training:** poisoning scan reviewed and signed off, dependencies hash-pinned, checkpoint hashing in
place, and generated files kept out of git. *Passed.*

### Stage 3: Training and checkpoints

- **Every checkpoint is saved with a SHA-256 hash.** When training resumes, the hash is checked before anything is
  loaded, and a mismatch stops the run. I tested this by flipping a single byte deep inside a saved checkpoint; it was
  refused.
- **The training data shards are hash-checked** against their manifest before training starts.
- **Data, checkpoints, logs, and model files never go into git** (`.gitignore`), and every push is scanned for
  secrets and personal information first.

### Stage 4: The C runtime

The runtime is the part that reads files a stranger might hand you, so it gets the most scrutiny.

- **Malformed files exit cleanly** with an error, never a crash: truncated files, wrong magic bytes, size mismatches,
  and NaN weights. Tested under AddressSanitizer and UndefinedBehaviorSanitizer.
- **Header values have hard limits, checked before any memory is allocated** (model width, layers, heads, vocabulary
  size, context length, and so on), so a hostile file can't make the runtime allocate gigabytes.
- **All size arithmetic is overflow-checked.**
- **Fuzzed:** over 140,000 randomly corrupted model and vocabulary files, from two independent fuzzers, produced zero
  crashes, sanitizer reports, or hangs.
- **The generation length is capped** at the model's context length, invalid command-line values are rejected, and an
  over-long prompt is refused.
- **`--sha256` refuses to load a model file whose hash doesn't match.**
- **The vocabulary file must be named explicitly.** It's never picked up automatically from next to the model, and its
  hash is recorded inside the model file at export, so a planted or stale vocabulary is refused.
- The runtime has no network access and runs no other programs. The only file it writes is the optional logits dump
  used for testing.

### Stage 5: Evaluation

- My reference answers are run with plain Python, which is acceptable only because I wrote them.
- **Code the model writes is never run outside a sandbox** (`sandbox/`). The sandbox runs code in a separate process,
  with no network, an empty temporary folder, CPU, memory, and disk limits, a 5-second timeout, and no secrets in its
  environment. It's built, and it held against 26 deliberate escape attempts. None of the current evaluation questions
  run model code, so it isn't wired in yet. If a question ever does, the sandbox is mandatory.

**Gate before running any model-written code:** the sandbox, in use. *Not needed yet.*

### Stage 6: Refusal training

- **The instruction-tuning data teaches the model to decline clearly harmful requests**, briefly and without
  lecturing.
- **It also includes harmless requests that look similar** (lab safety in chemistry, how encryption works, the history
  of weapons) answered normally. Without them, a small model learns to refuse ordinary coursework.
- **Both are measured, not assumed.** Evaluation reports two rates on prompts the model never saw in training: how often
  it refuses harmful requests (should be high), and how often it wrongly refuses harmless look-alikes (should be low).
- **This is a limit, not a guarantee.** A 110M-parameter model's refusals are shallow and can be talked around. It
  doesn't replace the controls in Stage 8.

### Stage 7: Releasing the model

- **Every release is a signed bundle.** It contains the model files, a list of their SHA-256 hashes, and a signed
  manifest naming the version. The signing key is mine, and the public key is published separately.
- **Anyone can verify a download** with `release/verify_release.py` before running it. It refuses a bundle that has
  been altered, relabeled as a different version, rolled back to an older version, or signed with a different key.
  See [`release/README.md`](release/README.md).
- **The model card** ([`MODEL_CARD.md`](MODEL_CARD.md)) states what the model is for, what it can't do, and the license
  and credits for every training source.

**Gate before sharing the model with anyone:** runtime header limits and hash checking, clean fuzzing, a signed
release, the model card, and a security review. *The tooling is built and tested; the first signed release waits for
the trained model.*

### Stage 8: Hosting it online (not built)

**The local student app (W8)** is the one network-facing piece built so far. `xlm --serve` answers only on 127.0.0.1,
requires a fresh random 256-bit token on every launch (carried in the URL fragment, never a query string, and checked in
constant time), and rejects requests with the wrong `Host` or `Origin`. The page shows model text only as text and
diagrams only as images, so nothing the model writes can run. Calculator results in the chat history are recomputed,
never trusted. A deliberate attack on it passed on 2026-12-22 (gate G6, D52), after a fix that moved Mermaid drawing into a sealed
sandbox frame so nothing in a diagram can reach the page holding the token. That sign-off covers 127.0.0.1 only. Everything below applies before Vyom is
put online anywhere.

Nothing about this model may be exposed on a network (a web page, an API, or a bot) until every item below is built and
a security review passes:

1. **Local only by default.** A local server requires a random token generated at each launch, plus `Host` and `Origin`
   header checks.
2. **Authentication** for anything that isn't local: API keys or sign-in. No anonymous public endpoint.
3. **Rate limits per authenticated key**, on both requests per minute and tokens per day. Never trust a client-supplied
   IP header alone.
4. **Hard caps** on request size, prompt length, reply length, concurrent requests, and time per request. This is the
   main defense against overload.
5. **Bot defense:** authentication and rate limits first, then connection limits per IP at the reverse proxy.
6. **HTTPS only**, with security headers, and cross-origin access restricted to known sites.
7. **No tools on the hosted model**, so a manipulated prompt can only ever produce text.
8. **Logging without personal data:** request sizes and timing only, never full prompts by default, and never secrets.
9. **Output safety:** a basic filter for clearly harmful requests, plus a visible notice that answers may be wrong.
10. **A review before exposure:** a security review and a code review of the serving code, plus a load test of the caps.

## If something goes wrong

If I suspect tampering, poisoning, a leaked secret, or a runtime crash on untrusted input:

1. Stop the affected jobs.
2. Move the suspect file to `quarantine/`. Never delete it, because it's evidence.
3. Re-check every hash against the manifests.
4. Roll back to the last checkpoint that passes verification.
5. Rotate any exposed secret.
6. Write down what happened, why, and the fix, in the project notes and changelog.

## Status

| ID | Control | Status |
|---|---|---|
| S1-A | Hash-pinned dependencies | Done |
| S1-B | Poisoning scan, reviewed and signed off | Done |
| S1-C | Checkpoint hashing, verified on resume | Done |
| S1-D | Generated files and secrets kept out of git | Done |
| S1-E | Runtime header limits and `--sha256` | Done |
| S1-F | Runtime fuzzing | Done |
| S1-G | Sandbox for model-written code | Done (not wired in; no evaluation runs model code) |
| S1-H | Signed release and model card | Tooling and card done; first release waits for the trained model |
| — | Refusal training | Built into the instruction data; measured after fine-tuning |
| — | Hosting controls | Local student app (W8): security attack passed, signed off 2026-12-22 (gate G6, D52); 127.0.0.1 only. Any LAN or public hosting needs a new gate |
