# Vyom: a small language model built from scratch

Vyom is a 110M-parameter language model for college coursework (explanations, coding, physics, math with a calculator tool,
and simple diagrams), built entirely from scratch: data pipeline, tokenizer, training loop, evaluation, and a small C
runtime that runs it on an ordinary CPU with 16 GB of RAM or less. No pretrained weights are used.

[![Python tests](https://github.com/himank09/Project_X_llm/actions/workflows/python-tests.yml/badge.svg)](https://github.com/himank09/Project_X_llm/actions/workflows/python-tests.yml)
[![Runtime x86-64](https://github.com/himank09/Project_X_llm/actions/workflows/runtime-x86.yml/badge.svg)](https://github.com/himank09/Project_X_llm/actions/workflows/runtime-x86.yml)

## Status

**Pretraining is in progress.** No trained model has been released yet. When one is, it ships as a signed release with
[`MODEL_CARD.md`](MODEL_CARD.md), which covers intended use, known limits, training data, and licenses.
Current progress is tracked in [`PROGRESS.md`](PROGRESS.md).

## What's here

| Path | What it does |
|---|---|
| `data/pipeline/` | Downloads, filters, deduplicates, decontaminates, and scrubs personal data from the pretraining sources |
| `tokenizer/` | Byte-level BPE tokenizer (32,768 tokens) |
| `prep/` | Tokenizes the corpus into training shards in the approved mix |
| `model/`, `train/` | The transformer (MLX) and its pretraining and fine-tuning loops |
| `sft_data/` | Builds the instruction-tuning set; `authored/` holds this project's own examples |
| `evaluate/`, `eval/` | Checkpoint evaluation and scoring. The eval questions are not published; `eval/FROZEN.json` pins their hashes |
| `export/` | Converts trained weights to the runtime's `.xlm` format (f32, q8, q4) with parity checks |
| `runtime/` | The C inference runtime: AVX2/NEON and portable builds for macOS, Linux, and Windows |
| `calc/` | The calculator tool the model calls for arithmetic |
| `release/` | Builds and verifies signed release bundles |
| `security/`, `sandbox/` | Training-data poisoning scan and a sandbox for running model-written code |
| `contracts/` | The written specs each delegated component was built against |

Design decisions and their reasons are in [`PROJECT_NOTES.md`](PROJECT_NOTES.md); the security protocol is in
[`SECURITY.md`](SECURITY.md); a per-file map is in [`FILE_INDEX.md`](FILE_INDEX.md).

## Build and test

Python 3.14. Training uses MLX, so it needs Apple Silicon; the C runtime builds anywhere.

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
make -C runtime xlm
.venv/bin/python -m unittest model/test_model.py runtime/test_runtime.py
```

Windows builds use `runtime/build_windows.bat` (clang-cl). CI runs every suite on macOS arm64 and the runtime on
Linux and Windows x86-64.

## Running a model

```bash
runtime/xlm vyom-1.0.0/model_q8.xlm --vocab vyom-1.0.0/tokenizer.vocab --chat "What is Newton's second law?" --steps 128 --stop-eos --calc
```

The runtime program is called `xlm` and reads `.xlm` weight files, the project's internal format. Check a downloaded
release before using it; see [`release/README.md`](release/README.md).

## License

- **Code:** MIT, see [`LICENSE`](LICENSE).
- **Trained model and `sft_data/authored/`:** non-commercial, share-alike, as set out in
  [`MODEL_CARD.md`](MODEL_CARD.md), because part of the training text is licensed CC BY-NC-SA. The MIT license does not
  apply to them.
- **Third-party training data** keeps its own licenses, credited in the model card.
