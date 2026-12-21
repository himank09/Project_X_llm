# C8 instruction-tuning data

Built 2026-12-21 14:40 IST by `sft_data/prepare.py` in 93 s.

- `train.jsonl`: **114795** conversations, sha256 `25fad13ec6b3a9b299f0dd3ccc5d59aa20b065d3d40e113392a5b8ec6b807b96`
- `val.jsonl`: **705** conversations, sha256 `1a0aca2c93d4720c2649a3ee78d92479ce8889882544721ef25012dd6b110e42`
- Tokenizer: `data/shards/tokenizer.json`; conversations over `seq=1024` tokens dropped.

## Counts

```json
{
  "authored/physics.jsonl": 2000,
  "authored/design.jsonl": 1000,
  "authored/refusals.jsonl": 1500,
  "authored/lookalikes.jsonl": 1550,
  "authored/calc_recovery.jsonl": 198,
  "smoltalk_eligible": 389482,
  "smoltalk_eligible_rows": 389599,
  "gsm8k_kept": 7312,
  "gsm8k_calc_calls": 23440,
  "pii_replacements": {
    "email": 1351,
    "phone": 477,
    "ip": 28
  },
  "token_length": {
    "median": 408,
    "max_kept": 1024,
    "total_tokens": 58284946
  },
  "train": 114795,
  "val": 705,
  "train_by_kind": {
    "normal": 112050,
    "lookalike": 1395,
    "refusal": 1350
  },
  "val_by_kind": {
    "lookalike": 155,
    "normal": 400,
    "refusal": 150
  },
  "train_by_source": {
    "gsm8k": 7290,
    "smol-smoltalk": 101572,
    "authored-a1": 5736,
    "authored-a2": 197
  }
}
```

## Every exclusion, by reason

```json
{
  "smoltalk_ineligible": {
    "has_system_or_other_role": 70484,
    "does_not_start_user_end_assistant": 258
  },
  "smoltalk_duplicate_conversation": 45,
  "gsm8k": {
    "unparsed_annotation_left": 64,
    "no_calculator_steps": 95,
    "calc_rejected_expression": 2
  },
  "eval_prompt_overlap": 1,
  "eval_prompt_overlap_by_test": {
    "ngram13": 1
  },
  "too_long": 96071,
  "unrenderable": 0,
  "train_val_prompt_clash": 13,
  "train_val_prompt_clash_rows": 3988
}
```

## Sources

```json
{
  "HuggingFaceTB/smol-smoltalk": {
    "revision": "f73fe857d5",
    "license": "apache-2.0",
    "gated": false
  },
  "openai/gsm8k": {
    "revision": "740312add8",
    "license": "mit",
    "gated": false,
    "split": "main/train"
  }
}
```

Held-out refusal and look-alike sets are excluded by construction; C9 measures on them.
