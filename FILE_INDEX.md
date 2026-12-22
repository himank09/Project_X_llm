# File Index

What each file does. Update it in the same edit that adds, moves, or removes a file.

| Path | Purpose | Owner |
|---|---|---|
| `PROJECT_NOTES.md` | Snapshot of now: goal, decisions and their reasons, facts versus estimates, plan, open questions, and next step. | Claude Code |
| `SECURITY.md` | Security protocol S1: threat model, controls per layer, gates G1–G6, incident response, and action items. | Claude Code |
| `requirements.lock` | Hash-pinned lockfile (S1-A). Install with `uv pip install --require-hashes -r requirements.lock`. | Claude Code |
| `.gitignore` | Keeps environment, data, weights, logs, runtime binaries, and secrets out of git (S1-D). | Claude Code |
| `CHANGELOG.md` | What changed and when, newest first. | Claude Code |
| `FILE_INDEX.md` | This map. | Claude Code |
| `README.md` | Public front door: what Vyom is, how to build the runtime and run it, and what MIT does not cover. | Antigravity session |
| `LICENSE` | MIT, for the code only. The weights and `sft_data/authored/` stay under the model card's NC-SA terms. | Antigravity session |
| `evaluate/rubric_judge.py` | Mechanical rubric judge (D39): met / unmet / not-checkable per criterion, scores an item only when every criterion is decided, and reports its own coverage. | Claude Code |
| `evaluate/test_rubric_judge.py` | 6 compound tests for the judge, including the measured 10-of-54 coverage and that a guessing judge fails. | Claude Code |
| `release/post_train_report.py` | P1: one command from a checkpoint to every release number (export, peak RSS, decode speed, q8/q4 parity), naming the hardware. | Antigravity session |
| `release/test_post_train_report.py` | Tests for P1. | Antigravity session |
| `release/REPORT_P1.md` | P1's findings, including q4's chat-greedy divergence from MLX at step 100. | Antigravity session |
| `requirements.txt` | Exact pinned versions for `.venv` (Python 3.14.11), including `pyarrow==26.0.1` for C1. | Claude Code |
| `.venv/` | Project virtual environment (910 MB). Not source. | Claude Code |
| `bench/common.py` | Shared Stage 0 settings: model sizes, vocabulary, sequence length, batch size, parameter and FLOP formulas, result output. | Claude Code |
| `bench/bench_torch.py` | PyTorch MPS training-throughput benchmark (fp32, or bf16 autocast). | Claude Code |
| `bench/bench_mlx.py` | MLX training-throughput benchmark (fp32, pure bf16, or mixed fp32-weight/bf16-compute). | Claude Code |
| `bench/run_sweep.py` | Runs every config in its own process and appends to `results/stage0_bench.jsonl`. Skips configs that already succeeded. | Claude Code |
| `bench/estimate.py` | Turns the results into the tok/s, memory, and days-to-train table. | Claude Code |
| `bench/parity_check.py` | Seam check that the PyTorch and MLX models compute the same function (CPU, identical weights). Exits non-zero on mismatch. | Claude Code |
| `model/config.py` | Model configs: D6 (110,119,680 parameters) and TINY for tests. | Claude Code |
| `model/model.py` | The production MLX GPT (C5): W1-named parameters, mixed precision, `loss_fn`, and `make_optimizer` (AdamW with bias correction). | Claude Code |
| `model/weights.py` | `to_w1_dict` and `from_w1_dict`: model to and from W1 weight dicts for `runtime/export.py`. | Claude Code |
| `model/test_model.py` | 3 compound C5 tests (structure, seam to the C runtime, training step). Run with `.venv/bin/python -m unittest model.test_model`. | Claude Code |
| `model/memorize.py` | Full-size memorization check, end to end through the C runtime. Run with `.venv/bin/python -m model.memorize --out-dir <scratch dir>`. | Claude Code |
| `results/c5_memorize.json` | Memorization check result. | Claude Code |
| `prep/pretokenize.py` | C4: final tokenizer plus xtok1 shards in the D7 mix. Run with `.venv/bin/python -m prep.pretokenize --clean data/clean --out data/shards --mix prep/mix_d7.json`. | Claude Code |
| `prep/verify_c4_output.py` | Independent check of C4's output against C1's text (hashes, counts, spans, exact decode of all val docs and 3,000 train docs). | Claude Code |
| `security/reports/c4_scan/REVIEW.md` | Gate G3 review of the poisoning scan on the C4 shards. | Claude Code |
| `contracts/A1_c8_authored.md` | Contract for Antigravity: authored C8 physics, design, refusal, look-alike, and held-out sets. | Claude Code |
| `sft_data/authored/` | A1's authored C8 data (physics, design, refusals, look-alikes, held-out sets) plus `MAIN_VERIFICATION.md`. | Antigravity, verified by Claude Code |
| `prep/drop_d27.json` | D27 document filter for C4: essay-mill and cheating-service ads in fineweb_edu and finemath. | Claude Code |
| `prep/mix_d7.json` | Approved training mix D7: shares and passes per source. | Claude Code |
| `prep/test_pretokenize.py` | 3 compound C4 tests on a synthetic C1-shaped fixture. Run with `.venv/bin/python -m unittest prep.test_pretokenize`. | Claude Code |
| `logs/c4_tokenizer_speed.log` | Tokenizer training and encoding speed measurements. | Claude Code |
| `sft_data/fetch_c8.sh` | C8: fetches smol-smoltalk and GSM8K at pinned revisions, resumable, hash-recorded. | Claude Code |
| `sft_data/prepare.py` | C8: builds `train.jsonl` / `val.jsonl` from both public sources plus the authored sets; GSM8K annotations become calculator pieces; PII scrub, decontamination, length limit, stratified split. | Claude Code |
| `sft_data/test_prepare.py` | 4 compound tests for the builder; 3 planted bugs confirmed caught. | Claude Code |
| `security/poison_scan.py` | S1-B poisoning scan over C4 shards: repeated passages across documents, plus repetition and rare-character outliers. Writes JSON and Markdown. | Claude Code |
| `security/test_poison_scan.py` | 3 compound S1-B tests, with a brute-force exactness check. Run with `.venv/bin/python -m unittest security.test_poison_scan`. | Claude Code |
| `logs/s1b_scale.log` | S1-B scale run: 200M tokens, time and peak memory. | Claude Code |
| `train/shards.py` | The xtok1 token shard format (C4 writes it, C6 reads it): uint16 files plus a manifest with SHA-256, checked fail-closed. | Claude Code |
| `calc/calc.py` | Calculator tool (D23): grammar, safe evaluator, and exact output format; the C runtime must match it. `python -m calc.calc` rewrites `calc/vectors.jsonl`. | Claude Code |
| `calc/vectors.jsonl` | Calculator parity vectors (input, output) for the runtime's tests. | Claude Code |
| `train/data.py` | Training windows in an exactly-once order fixed by (seed, step), plus a fixed validation set and its per-token source map (per-source val loss, bits per byte). | Claude Code |
| `train/checkpoint.py` | Atomic checkpoints with SHA256SUMS, verified before loading (S1-C), plus weights-only snapshots. | Claude Code |
| `train/train.py` | The C6 pretraining loop. Run with `.venv/bin/python -m train.train --config train/configs/m110.json`; it resumes automatically. | Claude Code |
| `train/sweep.py` | Learning-rate sweep (fit guardrail). Run with `.venv/bin/python -m train.sweep --plan train/configs/lr_sweep_m110.json [--dry-run]`. | Claude Code |
| `train/configs/lr_sweep_m110.json` | Default sweep plan for D6 (5 learning rates, 100 steps each, top 2 rerun with 2 more seeds). Not yet approved to launch. | Claude Code |
| `train/test_sweep.py` | 2 compound sweep tests. Run with `.venv/bin/python -m unittest train.test_sweep`. | Claude Code |
| `evaluate/checkpoints.py` | C9: evaluate every snapshot of a run on the eval bank. Run with `.venv/bin/python -m evaluate.checkpoints --run runs/m110 --tokenizer <tokenizer.json>`. | Claude Code |
| `evaluate/test_refusal.py` | Classifier accuracy on labeled phrasings and on A1's authored look-alike answers. | Claude Code |
| `evaluate/refusal.py` | Refusal / answer / unclear classifier for the D12 safety rates, with its limits stated. | Claude Code |
| `evaluate/test_checkpoints.py` | 2 compound C9 tests. Run with `.venv/bin/python -m unittest evaluate.test_checkpoints`. | Claude Code |
| `train/sft/template.py` | C8 chat template: render a conversation to ids plus a loss mask; build generation prompts. | Claude Code |
| `train/sft/sft.py` | C8 fine-tuning loop. Run with `.venv/bin/python -m train.sft.sft --config train/sft/configs/m110_sft.json`. | Claude Code |
| `train/sft/configs/m110_sft.json` | C8 config placeholder (data and lr wait on the C8 proposal). | Claude Code |
| `train/sft/test_sft.py` | 3 compound C8 tests. Run with `.venv/bin/python -m unittest train.sft.test_sft`. | Claude Code |
| `export/export_model.py` | Snapshot to runtime files with a parity gate. Run with `.venv/bin/python -m export.export_model --run <run> --snapshot best --tokenizer <json> --out dist/<name>`. | Claude Code |
| `export/test_export.py` | 2 compound export tests. Run with `.venv/bin/python -m unittest export.test_export`. | Claude Code |
| `progress.json` | Progress tracker source: one entry per deliverable, with its status. | Claude Code |
| `tools/progress.py` | Renders `PROGRESS.md` and `PROGRESS.html` from `progress.json`, cross-checked against the docs. Run with `.venv/bin/python tools/progress.py`. | Claude Code |
| `PROGRESS.md`, `PROGRESS.html` | Generated progress tiles. Don't edit by hand. | Claude Code |
| `train/configs/m110.json` | Main-run config (lr is a placeholder until the LR sweep). | Claude Code |
| `train/test_train.py` | 3 compound C6 tests. Run with `.venv/bin/python -m unittest train.test_train`. | Claude Code |
| `logs/c6_smoke.log` | Full-size smoke run: throughput, memory, and resume. | Claude Code |
| `results/stage0_bench.jsonl` | Raw Stage 0 results, one JSON row per config. | Claude Code |
| `logs/stage0_*.log` | Stage 0 install, sweep, parity, and noise-floor logs. | Claude Code |
| `contracts/D1_data.md` | Contract for C1, the data pipeline: pinned files, download cap, steps, tests, and stop conditions. Confirmed 2026-12-20 (cap 10 GB). | Claude Code |
| `contracts/T1_tokenizer.md`, `contracts/E1_eval.md` | Interface contracts for the Antigravity chunks C2 and C3. | Claude Code |
| `tokenizer/bpe.py` | C2 byte-level BPE `Tokenizer` (train, encode, decode, save, load), stdlib only. Verified by Rook against T1 on 2026-12-19. | Antigravity |
| `tokenizer/test_bpe.py` | 6 `unittest` contract tests. Run with `.venv/bin/python -m unittest tokenizer/test_bpe.py`. | Antigravity |
| `tokenizer/bench_bpe.py` | Reproduces the training-time, encode-speed, and compression numbers. Run with `.venv/bin/python -m tokenizer.bench_bpe`. | Antigravity |
| `tokenizer/DECISIONS.md`, `tokenizer/REPORT.md` | The agent's decision log (D1–D8) and its final report. | Antigravity |
| `eval/bank.jsonl` | C3 eval bank: 160 original college-style items (E1 schema). Verified by Rook; not yet frozen. | Antigravity |
| `eval/dev.jsonl`, `eval/report.jsonl` | 80/80 stratified split (seed 20261219). `report.jsonl` is sealed: use it only for final reporting. | Antigravity |
| `eval/split.py` | Builds the two splits from `bank.jsonl`. | Antigravity |
| `eval/verify_refs.py` | Checks reference answers by computing or running them, and checks schema and split integrity. Run with `.venv/bin/python eval/verify_refs.py`. | Antigravity |
| `eval/score.py` | `score(items, predictions)`: exact, numeric with tolerance and stated unit, or rubric (returns `needs_judge`). | Antigravity |
| `eval/test_score.py` | 3 compound scorer tests (dev only). Run with `.venv/bin/python -m unittest eval/test_score.py`. | Antigravity |
| `eval/DECISIONS.md`, `eval/REPORT.md` | The agent's decision log (D1–D7) and its final report. | Antigravity |
| `contracts/W1_runtime.md` | Contract for the `.xlm` weight format and the C runtime (C7). | Claude Code |
| `runtime/xlm.c`, `runtime/Makefile` | C7 C11 inference runtime: mmap loader, KV cache, f32 and int8, sampler, decoding. Build targets: `make`, `make single`, `make portable`, `make asan`. Verified by Rook on 2026-12-20. | Antigravity |
| `runtime/export.py` | Writes `.xlm` (f32 or q8) and the `.vocab` sidecar; `make_random(seed)` builds test weights. | Antigravity |
| `runtime/ref_forward.py` | numpy fp32 reference forward pass. | Antigravity |
| `runtime/test_runtime.py` | 6 contract tests. Run with `.venv/bin/python -m unittest runtime/test_runtime.py`. | Antigravity |
| `runtime/bench_runtime.py` | Reproduces the size, memory, and speed numbers. Run with `.venv/bin/python -m runtime.bench_runtime`. | Antigravity |
| `runtime/DECISIONS.md`, `runtime/REPORT.md` | The agent's decision log (D1–D10) and its final report. | Antigravity |
| `proposals/stage1_data.md` | Stage 1 data proposal: sources, mix, licenses, download sizes, and the C1 pipeline steps. Waiting for Himank's approval. | Claude Code |
| `logs/antigravity/` | Run logs from the Antigravity agents. | Antigravity |
| `contracts/D1a_split.md` | C1 ownership split: Part A fetch (Antigravity), Part B process (Claude Code) |
| `data/fetch/`, `data/FETCH_*.md` | C1 Part A fetch code, decisions, report (Antigravity) |
| `data/pipeline/core.py` | C1 Part B pure steps: split, clean, tokens, MinHash, contamination, PII scrub |
| `data/pipeline/run.py` | C1 Part B resumable driver, phases 1-5 over `data/raw/` to `data/clean/` |
| `data/pipeline/report.py` | C1 Part B `MANIFEST.json` and `REPORT.md` writer |
| `data/test_pipeline.py` | C1's 3 contract tests (offline fixtures) |
| `contracts/K1_shards.md` | Superseded by D13 (C4 is `prep/`); kept for history |
| `contracts/W2_runtime_hardening.md` | C7 follow-ups: S1-E, S1-F, C text encoder, opt-in AVX2 (Antigravity) |
| `runtime/REPORT_W2.md`, `runtime/fuzz.py`, `runtime/verify_encoder.py`, `runtime/*.h` | W2: hardening, fuzzer, C BPE encoder, SIMD kernels (accepted) |
| `evaluate/quirk_counts.py` | Counts answers that failed only on a scoring quirk (D44): punctuation-strict exact matches, and right-number/wrong-unit numerics. Recomputes tolerance, since the scorer returns before checking the value. Never changes a score. | Rook |
| `evaluate/test_quirk_counts.py` | 8 compound tests for the counters, each checked both ways: counts the quirk, and does not count an answer wrong on its merits. A blind counter fails 2. | Rook |
| `sft_data/authored/calc_recovery.jsonl` | 198 rows of recovery from a failed calculator call (D40). Every failed call carries `train:false`, so the broken expression is context and never a target. | Other session |
| `sft_data/authored/REPORT_A2.md` | Build report and sha256 for calc_recovery.jsonl. | Other session |
| `contracts/W8_student_app.md` | Spec for the student app (D48–D50): `xlm --serve`, a local-only chat page with SVG and Mermaid drawn as images, hosting controls for gate G6, and 8 required tests. | Rook (spec); runtime owner (build) |
| `security/w8_attack/` | Gate-G6 attack scripts for the W8 server: 66 access-control requests, prompt parity on the real tokenizer, and 21 malformed bodies under ASan. | Rook |
