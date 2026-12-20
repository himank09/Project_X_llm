# C8 instruction-tuning data

Built 2026-12-21 01:10 IST by `sft_data/prepare.py` in 80 s.

- `train.jsonl`: **113609** conversations, sha256 `63c0702714702f021650317839f0c3f0c0abb8fd149fbcb1401c475f77356a39`
- `val.jsonl`: **705** conversations, sha256 `1e2d4ac4ed57db623881e530bde9c077ff1d43f60b706c447f27e9254adb3795`
- Tokenizer: `data/shards/tokenizer.json`; conversations over `seq=1024` tokens dropped.

## Counts

```json
{
  "authored/physics.jsonl": 2000,
  "authored/design.jsonl": 1000,
  "authored/refusals.jsonl": 1500,
  "authored/lookalikes.jsonl": 1550,
  "smoltalk_eligible": 389599,
  "gsm8k_kept": 7312,
  "gsm8k_calc_calls": 23440,
  "pii_replacements": {
    "email": 1351,
    "phone": 477,
    "ip": 28
  },
  "token_length": {
    "median": 947,
    "max_kept": 1024,
    "total_tokens": 58236685
  },
  "train": 113609,
  "val": 705,
  "train_by_kind": {
    "normal": 110864,
    "refusal": 1350,
    "lookalike": 1395
  },
  "val_by_kind": {
    "lookalike": 155,
    "normal": 400,
    "refusal": 150
  },
  "train_by_source": {
    "smol-smoltalk": 100597,
    "authored-a1": 5739,
    "gsm8k": 7273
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
  "gsm8k": {
    "unparsed_annotation_left": 64,
    "no_calculator_steps": 95,
    "calc_rejected_expression": 2
  },
  "eval_prompt_overlap": 0,
  "too_long": 96052,
  "unrenderable": 0,
  "train_val_prompt_clash": 27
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
