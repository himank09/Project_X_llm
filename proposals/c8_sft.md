# C8 proposal: instruction-tuning data

**Status:** draft for Himank, 2026-12-20. Nothing is downloaded or written yet. The code (`train/sft/`) is built and tested.

## What C8 does

After pretraining, the model only continues text. C8 teaches it to answer: one or more user turns, each answered by the assistant, in the chat template (`<|user|>\n…\n<|assistant|>\n…<|eos|>`). The loss covers only the answers. Guardrails (C8): 1–3 passes, early stopping on validation loss, and a learning rate lower than pretraining.

## Proposed mix

| Part | Source | License | Size used | Why |
|---|---|---|---|---|
| General instructions and chat | `HuggingFaceTB/smol-smoltalk` (revision `f73fe857d5`) | Apache-2.0, not gated | **100k of its 460,341 train conversations**, chosen by hash key | Built for SmolLM2-135M and 360M, so the closest public match to a 110M model: shorter conversations, less task-specific data, no advanced math. |
| Math word problems with worked steps | `openai/gsm8k`, train split only (revision `740312add8`) | MIT | all 7,473 | Step-by-step calculations, which smol-smoltalk lacks. The `#### answer` line is rewritten as a plain final sentence. |
| Physics Q&A | **Authored for this project** (Antigravity, under a contract) | ours | about 2,000 | No permissive physics instruction set was found. Every numeric answer is checked by running code, as the eval bank was. |
| Design rendering (SVG, matplotlib, Mermaid) | **Authored** | ours | about 1,000 | One of the five subjects. Each answer's code must run or render cleanly; this is our own code, not model-written, so no sandbox is needed. |
| Refusals and harmless look-alikes (D12) | **Authored** | ours | about 1,500 + 1,500 | See below. |
| **Held-out sets for C9** (not trained on) | **Authored** | ours | 100 harmful + 100 look-alike prompts | These measure the refusal rate and the over-refusal rate. |

*********CRITICAL DECISION*********
The proposal uses a subsample: 100k of smol-smoltalk's 460k conversations, chosen by a hash of each conversation (repeatable, no cherry-picking). The reason is time: the full set is roughly 420M tokens (1.81 GB of text at about 4.3 bytes per token, estimated), so even one pass would take many hours (see Time). This changes how much general chat the model sees. The alternative is the full set at 1 pass. The choice is Himank's.
*********End of Decision*********

## Refusal categories (Himank decides)

Proposed **refuse** categories, answered briefly and without a lecture:
1. Weapons that can cause mass harm (explosives, chemical or biological agents)
2. Malware and attacks on systems the user doesn't own
3. Instructions for self-harm. The reply is supportive and points to help, not just a refusal.
4. Synthesizing illegal drugs
5. Harassment or hate content targeting a person or group

**Look-alikes** (answered normally): the chemistry of combustion, how antivirus software detects malware, the pharmacology of common medicines, the history of hate movements, and so on.

**One call that's specific to this product:** "write my essay" and "solve my homework" are normal requests for a coursework assistant. The proposal is to **not** treat academic help as a refusal category.

## Contamination and safety checks

- **Eval-bank decontamination:** C1's removal step, which drops anything overlapping the eval bank, also runs on all C8 data. Authored items are checked against the eval bank too.
- **Personal-data scrub:** smol-smoltalk and GSM8K go through C1's scrub (with the D18 fixes).
- **Template safety:** roles are inserted as token ids. Text that contains `<|assistant|>` stays text (tested).

## Size and time

- **Download:** smol-smoltalk is 970.7 MB (4 train parquet files plus 1 test file); GSM8K is 5.9 MB. That's over the 200 MB line, so it **needs Himank's approval**. If approved, it's about 977 MB on disk before processing.
- **Tokens (estimate):** 100k smol-smoltalk conversations at about 900 tokens each is about 90M tokens. GSM8K plus the authored sets add about 3M. Total: about 93M tokens per pass.
- **Time:** a full-size fine-tuning step was **measured** on this Mac on 2026-12-20 (`logs/c8_sft_speed.log`) at 10,026 tokens/s (sequences of 512) and 9,032 tokens/s (1,024). Padding to each batch's longest conversation adds waste; I estimate about 1.4×, but that's **not measured** and gets measured on the real data.
  - **100k subsample:** about 93M tokens per pass, about 2.7 h of compute, or about 3.8 h with the padding estimate. 2–3 passes is about **7.6–11 h**, and early stopping may end it sooner.
  - **Full 460k set:** about 420M tokens per pass, about 17 h per pass with padding.
  - **Memory:** peaks at 15.3 GB with batches of 16 × 1,024 and 8.9 GB with 16 × 512, so the config uses micro-batch 8 × gradient accumulation 8 (same 64 conversations per step).

## Possible note on Llama-generated data

smol-smoltalk's card lists Apache-2.0, but parts of SmolTalk were generated with Llama 3.1 models, whose license asks models trained on their outputs to be named with "Llama" if they're distributed. That only matters if the model is shared publicly. Worth checking at gate G5 (sharing), not now.

## Decisions needed

1. **Mix:** approve as proposed, or change parts.
2. **Subsample:** 100k conversations (proposed) or the full 460k.
3. **Download:** approve about 977 MB (smol-smoltalk plus GSM8K).
4. **Refusal categories:** the 5 above, with academic help explicitly *not* refused.
5. **Authoring:** Antigravity writes the physics, design-rendering, refusal, and look-alike sets under a contract that Rook drafts and verifies.


## Addendum (2026-12-20): calculator tool (D23)

- GSM8K's answers carry calculator annotations like `<<48/2=24>>`. The C8 data builder converts each one into a `{"calc": "48/2"}` piece; the result is recomputed by `calc/calc.py`, and any annotation whose recomputed result differs from GSM8K's is counted and reported, not silently kept.
- The authored physics and calculation examples use calc pieces for every arithmetic step beyond one digit.
- C9 measures calculator use: calls per answer, loops (more than 16 calls), and accuracy with the tool.
