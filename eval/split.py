"""Deterministic stratified 80/80 split for Contract E1 (`eval/bank.jsonl`).

Splits `eval/bank.jsonl` (160 items) into:
  - `eval/dev.jsonl` (80 items): development/inspection split
  - `eval/report.jsonl` (80 items): sealed reporting split

Stratifies by `(subject, difficulty, scoring)` with a fixed seed so both splits
have identical counts across every subject, difficulty level, and scoring mode.

Run with:
    .venv/bin/python eval/split.py
"""

from __future__ import annotations

from collections import defaultdict
import json
import pathlib
import random

EVAL_DIR = pathlib.Path(__file__).resolve().parent
BANK_PATH = EVAL_DIR / "bank.jsonl"
DEV_PATH = EVAL_DIR / "dev.jsonl"
REPORT_PATH = EVAL_DIR / "report.jsonl"
SPLIT_SEED = 20261219


def load_jsonl(path: pathlib.Path) -> list[dict]:
    items: list[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            obj = json.loads(stripped)
            if not isinstance(obj, dict):
                raise ValueError(f"{path}:{line_no}: expected JSON object")
            items.append(obj)
    return items


def write_jsonl(path: pathlib.Path, items: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        for item in items:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")


def stratified_split(
    items: list[dict], seed: int = SPLIT_SEED
) -> tuple[list[dict], list[dict]]:
    """Split items 50/50 stratified by (subject, difficulty, scoring)."""
    seen_ids: set[str] = set()
    strata: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    for item in items:
        iid = item["id"]
        if iid in seen_ids:
            raise ValueError(f"Duplicate item ID in bank: {iid!r}")
        seen_ids.add(iid)
        key = (item["subject"], item["difficulty"], item["scoring"])
        strata[key].append(item)

    rng = random.Random(seed)
    dev_items: list[dict] = []
    report_items: list[dict] = []

    for key in sorted(strata.keys()):
        group = sorted(strata[key], key=lambda x: x["id"])
        if len(group) % 2 != 0:
            raise ValueError(
                f"Stratum {key} has odd size {len(group)}; cannot split 50/50 cleanly."
            )
        rng.shuffle(group)
        half = len(group) // 2
        dev_items.extend(group[:half])
        report_items.extend(group[half:])

    # Keep deterministic ID order inside each split file
    dev_items.sort(key=lambda x: x["id"])
    report_items.sort(key=lambda x: x["id"])
    return dev_items, report_items


def main() -> None:
    items = load_jsonl(BANK_PATH)
    if len(items) != 160:
        raise SystemExit(f"Expected 160 items in {BANK_PATH}, got {len(items)}")

    dev_items, report_items = stratified_split(items, seed=SPLIT_SEED)
    write_jsonl(DEV_PATH, dev_items)
    write_jsonl(REPORT_PATH, report_items)

    print(
        f"Split {len(items)} items (seed={SPLIT_SEED}) -> "
        f"{DEV_PATH.name} ({len(dev_items)}) + {REPORT_PATH.name} ({len(report_items)})"
    )


if __name__ == "__main__":
    main()
