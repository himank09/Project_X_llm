# Project X progress

Generated 2026-12-22 22:36 IST by `tools/progress.py` from `progress.json`.

**Overall: 84% done (39 of 46 deliverables), 16% left.**

| Area | Done | Left | Count |
|---|---|---|---|
| Data | 100% | 0% | 6 of 6 |
| Model and training | 85% | 15% | 6 of 7 |
| Instruction tuning | 83% | 17% | 5 of 6 |
| Evaluation | 66% | 34% | 4 of 6 |
| Runtime | 90% | 10% | 9 of 10 |
| Security | 81% | 19% | 9 of 11 |

**Gates passed: 4 of 6** (G1 passed, G2 passed, G3 passed, G4 waiting, G5 waiting, G6 passed)

**Known time ahead** (measured estimates, lower bounds):

- Main pretraining run (110M, 2.2B tokens): 2.45 days (59 h)
- Total: 2.45 days (59 h), plus jobs not yet measured (C4 run, fine-tuning, evals).

_Method: Each tile counts concrete deliverables: done means finished and verified; in progress counts as not done. Percentages are rounded down and count deliverables, not effort or time. Gates aren't counted._

## Data (100%)

- [x] Download all 6 sources (within 10 GB cap)
- [x] Filter, dedup, decontaminate, scrub personal data, write output
- [x] Independent verification of C1 output
- [x] BPE tokenizer (built and verified)
- [x] Tokenizing script, mix and passes (D7, D17)
- [x] Tokenize the real corpus into training shards

## Model and training (85%)

- [x] Stage 0 benchmark: framework and size
- [x] Model plus memorization check
- [x] Training loop: resume, checkpoints, logging
- [x] Learning-rate sweep tooling
- [x] Learning-rate sweep run (D15) (Rook: started 23:35, 9 runs, ~6.4 h (ETA about 06:00 IST))
- [~] Main pretraining run (110M, 2.2B tokens)
- [x] LR sweep extends once past an edge result, then asks (D22)

## Instruction tuning (83%)

- [x] Instruction data, incl. refusals and look-alikes (D12)
- [x] Fine-tuning code with chat template (train/sft/)
- [ ] Fine-tuning run
- [x] Calculator tool: spec, safe reference evaluator, parity vectors (D23)
- [x] Calculator special tokens in the tokenizer, before C4 (D23)
- [x] Calculator in the C8 template and C9 tool-aware eval (D23)

## Evaluation (66%)

- [x] Eval bank: 160 items, references verified by code
- [ ] Eval bank reviewed and frozen by Himank (Himank)
- [x] Checkpoint eval runner
- [ ] Evals on real checkpoints, reading outputs
- [x] Eval bank edits finished and frozen; C1 decontamination rerun against it (D19)
- [x] Refusal and over-refusal measurement (D12)

## Runtime (90%)

- [x] C inference runtime (loader, KV cache, sampler, f32, int8)
- [x] int4 runtime path (contract W3)
- [x] Export pipeline: snapshot to f32/q8 runtime files, parity-checked
- [x] Runtime stops at <|eos|> and supports the chat template
- [ ] Trained model exported and running on a 16 GB CPU
- [x] Windows build of the runtime (D20) (Antigravity (W5), accepted by the other session on macOS 23:32)
- [x] Runtime tested on real Intel/AMD hardware, Windows and Linux (D20) (Blocked: needs the GitHub repo (D25) and Himank's OK to push)
- [x] Calculator in the C runtime at exact parity with calc/vectors.jsonl (D23)
- [x] Student app: local browser chat, SVG and Mermaid drawn (W8, D48-D50)
- [x] Student app attacked by Rook; hosting controls pass gate G6

## Security (81%)

- [x] Security protocol written (SECURITY.md)
- [x] Hash-pinned dependencies
- [x] Poisoning scan tool
- [x] Poisoning scan run and reviewed
- [x] Checkpoint hashing and verification
- [x] Git ignore rules
- [x] Runtime header limits, --sha256, no vocab auto-discovery
- [x] Runtime fuzzing
- [x] Sandbox for running model-written code (Antigravity, contract X1 since 00:12; the other session attacks it before G4)
- [ ] Signed release and model card
- [ ] Two-track review before each milestone
