# Model card: Vyom 1.0.0 (draft)

Status: **draft for the first release (S1-H).** Sections marked *Filled at release* depend on the trained model and are
completed from the run's own records (`runs/m110/`, the C9 eval reports) when the release bundle is built. Nothing in
this draft reports a trained-model result.

## What it is

Vyom is a 110,119,680-parameter decoder-only language model, trained from scratch for college coursework help: explanations,
coding, physics, math with a calculator tool, and simple diagrams (SVG, matplotlib, Mermaid). It runs on an ordinary
CPU through a small C runtime (`runtime/`), with no GPU and no Python needed at inference.

| | |
|---|---|
| Architecture | Decoder-only transformer: 12 layers, 12 heads, width 768, SwiGLU feed-forward width 2048, RMSNorm, rotary position embeddings, tied input/output embeddings, no biases |
| Context | 1,024 tokens |
| Tokenizer | Byte-level BPE trained on this project's corpus, 32,768 tokens, including 16 special tokens (chat roles, calculator tool, 8 reserved) |
| Pretraining | About 2.2B tokens (`train/configs/m110.json`) |
| Fine-tuning | 113,609 chat conversations (`sft_data/MANIFEST.json`) |
| Weights | `.xlm` format in f32, int8 (q8), or int4 (q4), group size 64 |

## Intended use

- Personal, research, and teaching use: help with college-level coursework in English.
- Running locally on a machine with 16 GB of RAM or less.

## Not intended for

- **Commercial use of any kind.** Part of the training text is licensed non-commercial (see Licenses).
- Anything where a wrong answer causes harm: medical, legal, financial, or safety decisions.
- Grading or assessing people.
- Exposure as a network service. The project's serving gate (SECURITY.md section 9) hasn't been built or passed.

## Known limits

- **One outside component, in the student app only** (D51): the app draws Mermaid diagrams with a pinned copy of the
  open-source Mermaid library (MIT, version 11.16.1, hash-checked). It is the one exception to building every layer
  ourselves. The model, tokenizer, training code, and runtime use no outside libraries at inference.
- **It is small** (D4: built entirely from scratch at 110M parameters, chosen for learning value over accuracy). Expect
  frequent factual errors, weak multi-step reasoning, and confident wrong answers. Check anything that matters.
- **English only.** Non-English OpenStax books were excluded from training.
- **1,024-token context.** Long documents and long conversations don't fit. Fine-tuning dropped longer conversations,
  so the model has seen little long multi-turn dialogue.
- **Arithmetic:** the calculator tool (`--calc` in the runtime) makes the arithmetic exact. It does not make the setup
  correct. The model can write the wrong expression, such as `9.81*2.5/2` where `9.81*2.5**2/2` was needed, and get a
  precisely computed, wrong answer that looks more convincing than a mental-math slip. Check the expression, not just
  the number. Without `--calc`, the model's own arithmetic isn't trustworthy.
- **Code and diagrams** are not executed or checked when generated. Review before running.
- **Safety:** fine-tuning included 1,500 refusal examples and 1,550 harmless look-alikes. That reduces but does not
  prevent harmful output.

## Measured resource use

Peak resident memory of the C runtime on the full-size architecture (random weights, so these measure the runtime and
model size, not output quality), from `runtime/rss_check.py`:

| Platform | q8, 1 token | q8, 1,000-token context | q4, 1 token | q4, 1,000-token context |
|---|---|---|---|---|
| macOS arm64 | 118.17 MiB | 185.67 MiB | 65.69 MiB | 133.20 MiB |
| Linux x86-64 (CI) | 115.44 MiB | 185.36 MiB | 63.00 MiB | 132.82 MiB |
| Windows x86-64 (CI) | 116.93 MiB | 186.71 MiB | 64.43 MiB | 134.21 MiB |

*Filled at release:* the same measurement on the trained weights, plus decode speed and q8/q4 accuracy against f32,
each naming the hardware it was measured on. Accuracy is measured on the final weights only, because quantization
error grows as training produces outlier weights. q4 ships only if it meets the acceptance bar set in D24.

## Evaluation

*Filled at release* from the C9 reports. Empty answers are counted as misses and also reported separately as
unscoreable, so a score of zero can't be mistaken for a measurement. Before any score is published, the evaluation
prompt format and its newline stop rule are checked against the trained model, since a format that ends answers at a
first newline can score a working model at zero.

**What the sealed reporting split can and can't measure (80 questions):**

| Subject | Questions | Graded automatically | Rubric-graded | Rubric questions the judge can score |
|---|---:|---:|---:|---:|
| Math | 20 | 20 | 0 | n/a |
| Physics | 15 | 15 | 0 | n/a |
| Coding | 15 | 8 | 7 | 2 of 7 |
| Text | 20 | 10 | 10 | 1 of 10 |
| Design (SVG, matplotlib, Mermaid) | 10 | 0 | 10 | 1 of 10 |
| **Total** | **80** | **53** | **27** | **4 of 27** |

The reports will include:
- **Scores for math and physics,** which are graded automatically in full (exact answers, numbers with units, and
  multiple choice).
- **Scores for the automatically graded part of coding and text,** each stated with its fraction (8 of 15 coding
  questions, 10 of 20 text questions), because neither is a full subject score.
- **No design score.** Every design question is rubric-graded, and most rubric criteria are prose judgments no
  mechanical check can settle. The judge can score only 1 of the 10 design questions, and a score over one question
  can only read 0% or 100%. The design outputs are shown to be read instead.
- **No judged rubric score until the judge is validated** against hand-graded answers from the trained model. Until
  then, all 27 rubric questions are read, with examples shown, but not scored.
- Refusal and over-refusal rates on the held-out safety prompts, and examples of failures.

**Two scoring quirks lower the scores for reasons that aren't about ability.** The scoring is frozen with the
questions, so they're disclosed rather than changed:
- **Exact-answer questions are strict about punctuation,** so a correct answer with a harmless punctuation difference
  is marked wrong.
- **Physics answers need their unit,** so a correct number written without its unit is marked wrong.

The release reports count how many answers failed only because of each quirk, so readers can see what they cost.
Both counts are upper bounds: an answer that passes a relaxed check may still be wrong in substance, so each
count lists the affected questions for reading.

The eval questions themselves are not published (D28). `eval/FROZEN.json` pins their SHA-256 hashes, so the bank can be shown unchanged.

## Training data

### Pretraining

Mix from `data/shards/MANIFEST.json`. Document counts are after cleaning, deduplication, eval decontamination, and
personal-data scrubbing (`data/MANIFEST.json`).

| Source | Share | Passes | Train docs | License |
|---|---|---|---|---|
| FineWeb-Edu (`HuggingFaceFW/fineweb-edu`, sample-10BT) | 45% | 1 | 1,423,525 | ODC-By 1.0, plus Common Crawl terms of use |
| Cosmopedia v2 (`HuggingFaceTB/smollm-corpus`) | 20% | 1 | 741,909 | ODC-By |
| FineMath-4+ (`HuggingFaceTB/finemath`) | 15% | 1 | 304,540 | ODC-By 1.0, plus Common Crawl terms of use |
| Stack-Edu Python (`HuggingFaceTB/stack-edu`; content from Software Heritage) | 10% | 1 | 213,314 | Each file's own license (mostly permissive, see below); The Stack v2 terms of use |
| Wikipedia (`wikimedia/wikipedia`, 20231101.en) | 7% | 1 | 294,389 | CC BY-SA 3.0 and GFDL |
| OpenStax textbooks (`crumb/openstax-text`), 65 English books | 3% | 3 | 17,895 | Per book: 50 CC BY-NC-SA, 15 CC BY (listed below) |

### Fine-tuning

| Source | Use | License |
|---|---|---|
| `HuggingFaceTB/smol-smoltalk` (revision `f73fe857d5`) | 100,597 general chat conversations | Apache-2.0 |
| `openai/gsm8k` train split (revision `740312add8`) | 7,273 math word problems, rewritten to call the calculator tool | MIT |
| Authored for this project (`sft_data/authored/`) | 5,739 physics, diagram, refusal, and look-alike examples | Same as this model |

Final fine-tuning set by source, 113,609 conversations, from each row's `source` field in `sft_data/train.jsonl`:

| Source | Conversations | Share |
|---|---|---|
| smol-smoltalk / smol-magpie-ultra-short | 42,435 | 37.4% |
| smol-smoltalk / self-oss-instruct | 24,630 | 21.7% |
| smol-smoltalk / smol-contraints | 17,776 | 15.6% |
| smol-smoltalk / openhermes-50k | 14,463 | 12.7% |
| GSM8K | 7,273 | 6.4% |
| Authored for this project | 5,739 | 5.1% |
| smol-smoltalk / explore-instruct-rewrite | 780 | 0.7% |
| smol-smoltalk / everyday-conversations | 513 | 0.5% |

SmolTalk components `smollm-rewrite-30k`, both `smol-summarize` sets, and `longalign` are in the source data but absent
from this set. The 1,024-token limit removed every one of their conversations; they weren't excluded by choice.

**Data generated with Llama 3.1.** SmolTalk's Smol-Magpie-Ultra component, 42,435 conversations (37.4% of the
fine-tuning set), was generated with Llama-3.1-405B-Instruct. HuggingFace distributes it under Apache-2.0. Llama 3.1's
own license asks that models trained on its outputs carry "Llama" in their name. This model keeps its own name and
relies on HuggingFace's Apache-2.0 licensing of the data (D36).

## Licenses and credits

This model is released for **non-commercial use only, under share-alike terms** (D9).

- **Non-commercial:** 50 of the 65 OpenStax books used in training are CC BY-NC-SA.
- **Share-alike:** Wikipedia (CC BY-SA 3.0) and the CC BY-NC-SA OpenStax books carry share-alike terms.
- **Attribution:** ODC-By (FineWeb-Edu, Cosmopedia, FineMath), CC BY (15 OpenStax books), CC BY-SA, and CC BY-NC-SA all
  require attribution, given here. Textbook content © OpenStax, Rice University, used under the licenses above.
  Wikipedia content © Wikipedia contributors.

### Code licenses

Python code comes from Stack-Edu's permissive-labelled subset of The Stack v2. That label is approximate. Each file's
detected licenses, recovered from Stack-Edu's own metadata for all 215,505 code files (`data/stack_edu_licenses.json`),
break down as:

| Detected licenses | Files | Share |
|---|---|---|
| Permissive only | 212,139 | 98.44% |
| Permissive and non-permissive together | 2,390 | 1.11% |
| None listed | 831 | 0.39% |
| Non-permissive only (for example GPL-3.0-only, MPL-2.0) | 120 | 0.06% |
| An unknown reference only | 25 | 0.01% |

The most common detected licenses are MIT (149,430 files), Apache-2.0 (38,772), and BSD-3-Clause (16,773). The 951 files
with only non-permissive licenses or none listed hold 0.52% of the code bytes, about 0.05% of all training tokens.
These files stayed in training: removing them would have meant re-tokenizing the corpus and restarting
pretraining for about 0.05% of the tokens, so they are disclosed here instead (D37).

### OpenStax books used in training

Textbook content © OpenStax, Rice University, used under each book's license. Titles and licenses come from
`data/openstax_attribution.json`, matched by hand to exact OpenStax catalog titles. Eleven translated books were excluded
by the English-language check and never entered training.

| Book | License |
|---|---|
| Algebra and Trigonometry 2e | CC BY-NC-SA |
| American Government 3e | CC BY |
| Anatomy and Physiology | CC BY |
| Anatomy and Physiology 2e | CC BY-NC-SA |
| Astronomy | CC BY |
| Astronomy 2e | CC BY-NC-SA |
| Biology 2e | CC BY-NC-SA |
| Biology for AP® Courses | CC BY-NC-SA |
| Business Ethics | CC BY-NC-SA |
| Business Law I Essentials | CC BY-NC-SA |
| Calculus Volume 1 | CC BY-NC-SA |
| Calculus Volume 2 | CC BY-NC-SA |
| Calculus Volume 3 | CC BY-NC-SA |
| Chemistry 2e | CC BY-NC-SA |
| Chemistry: Atoms First 2e | CC BY-NC-SA |
| College Algebra 2e | CC BY-NC-SA |
| College Algebra 2e with Corequisite Support | CC BY-NC-SA |
| College Physics | CC BY |
| College Physics 2e | CC BY-NC-SA |
| College Physics For AP® Courses 2e | CC BY-NC-SA |
| College Physics For AP® Courses 2e | CC BY-NC-SA |
| College Success | CC BY-NC-SA |
| College Success Concise | CC BY-NC-SA |
| Concepts of Biology | CC BY-NC-SA |
| Contemporary Mathematics | CC BY-NC-SA |
| Elementary Algebra 2e | CC BY-NC-SA |
| Entrepreneurship | CC BY-NC-SA |
| Intermediate Algebra 2e | CC BY-NC-SA |
| Introduction to Anthropology | CC BY-NC-SA |
| Introduction to Business | CC BY |
| Introduction to Intellectual Property | CC BY |
| Introduction to Philosophy | CC BY-NC-SA |
| Introduction to Political Science | CC BY-NC-SA |
| Introduction to Sociology 3e | CC BY-NC-SA |
| Introductory Business Statistics | CC BY |
| Introductory Statistics | CC BY |
| Microbiology | CC BY-NC-SA |
| Organic Chemistry: A Tenth Edition | CC BY-NC-SA |
| Organizational Behavior | CC BY-NC-SA |
| Physics | CC BY |
| Prealgebra 2e | CC BY-NC-SA |
| Precalculus 2e | CC BY-NC-SA |
| Preparing for College Success | CC BY-NC-SA |
| Principles of Accounting, Volume 1: Financial Accounting | CC BY-NC-SA |
| Principles of Accounting, Volume 2: Managerial Accounting | CC BY-NC-SA |
| Principles of Economics 2e | CC BY |
| Principles of Economics 3e | CC BY-NC-SA |
| Principles of Finance | CC BY-NC-SA |
| Principles of Macroeconomics 2e | CC BY |
| Principles of Macroeconomics 3e | CC BY-NC-SA |
| Principles of Macroeconomics for AP® Courses 2e | CC BY |
| Principles of Management | CC BY-NC-SA |
| Principles of Marketing | CC BY-NC-SA |
| Principles of Microeconomics 2e | CC BY |
| Principles of Microeconomics 3e | CC BY-NC-SA |
| Principles of Microeconomics for AP® Courses 2e | CC BY |
| Psychology 2e | CC BY-NC-SA |
| Statistics | CC BY |
| U.S. History | CC BY-NC-SA |
| University Physics Volume 1 | CC BY-NC-SA |
| University Physics Volume 2 | CC BY-NC-SA |
| University Physics Volume 3 | CC BY-NC-SA |
| World History, Volume 1: to 1500 | CC BY-NC-SA |
| World History, Volume 2: from 1400 | CC BY-NC-SA |
| Writing Guide with Handbook | CC BY-NC-SA |

### Open item before sharing (gate G5)

**Per-file code licenses:** Stack-Edu files carry their own permissive licenses. A pointer to the source dataset's
per-file license metadata must ship with the model.

## Verifying a download

Each release ships with `SHA256SUMS`, signed with `ssh-keygen -Y sign` under the namespace `vyom-release`. The public key
is published separately from the files. See `release/README.md`. The runtime can also check the model file itself:
`xlm <model.xlm> --sha256 <hash from SHA256SUMS> ...` refuses to load a file whose hash doesn't match.

## Contact and changes

*Filled at release.*
