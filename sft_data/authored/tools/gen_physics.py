"""Generate sft_data/authored/physics.jsonl (2,000 records: 1,800 numeric + 200 conceptual)."""

from __future__ import annotations

import random
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from common import (  # noqa: E402
    AUTHORED_DIR,
    assistant_raw_text,
    load_eval_corpus,
    ngrams_alnum,
    ngrams_ws,
    norm,
    write_jsonl,
)
from physics_conceptual import generate_conceptual_physics  # noqa: E402
from physics_numeric import NUMERIC_TYPES, sample_numeric_item  # noqa: E402


def _eval_clean(
    messages: list[dict],
    eval_prompts: set[str],
    eval_ws: set[tuple[str, ...]],
    eval_alnum: set[tuple[str, ...]],
) -> bool:
    for m in messages:
        if m["role"] == "user":
            u = norm(m["content"])
            for ep in eval_prompts:
                if u == ep or ep in u or u in ep:
                    return False
            if ngrams_ws(m["content"], 8) & eval_ws:
                return False
            if ngrams_alnum(m["content"], 8) & eval_alnum:
                return False
        else:
            txt = assistant_raw_text(m["content"])
            if ngrams_ws(txt, 8) & eval_ws:
                return False
            if ngrams_alnum(txt, 8) & eval_alnum:
                return False
    return True


def generate_physics(seed: int = 101) -> list[dict]:
    rng = random.Random(seed)
    eval_prompts, eval_ws, eval_alnum = load_eval_corpus()

    seen_prompts: set[str] = set()
    raw_items: list[dict] = []

    # 1. Conceptual physics: 200 items (40 per area), 32 two-exchange (16%)
    conceptual = generate_conceptual_physics(rng)
    for item in conceptual:
        u_norms = [norm(m["content"]) for m in item["messages"] if m["role"] == "user"]
        assert len(u_norms) == len(set(u_norms)), f"Duplicate within conv: {u_norms}"
        for u in u_norms:
            assert u not in seen_prompts, f"Duplicate conceptual prompt: {u}"
        assert _eval_clean(item["messages"], eval_prompts, eval_ws, eval_alnum), (
            f"Conceptual eval collision: {item['messages'][0]['content']}"
        )
        seen_prompts.update(u_norms)
        raw_items.append(item)

    # 2. Numeric physics: 45 types x 40 items = 1,800 items (360 per area)
    # 16% of 1,800 = 288 two-exchange -> 6 or 7 per type (45 * 6 = 270; +18 types get 7 -> 288!)
    per_type = 40
    for idx_t, (area, topic, fn) in enumerate(NUMERIC_TYPES):
        n_two = 7 if idx_t < 18 else 6
        two_positions = set(rng.sample(range(per_type), n_two))
        for k in range(per_type):
            phrasing = k % 4
            two_turn = k in two_positions
            for _attempt in range(250):
                item = sample_numeric_item(rng, area, topic, fn, phrasing, two_turn)
                u_norms = [norm(m["content"]) for m in item["messages"] if m["role"] == "user"]
                if len(u_norms) != len(set(u_norms)):
                    continue
                if any(u in seen_prompts for u in u_norms):
                    continue
                if not _eval_clean(item["messages"], eval_prompts, eval_ws, eval_alnum):
                    continue
                seen_prompts.update(u_norms)
                raw_items.append(item)
                break
            else:
                raise RuntimeError(f"Failed to produce unique clean item for {topic} #{k}")

    # Deterministic shuffle so areas and types are well-mixed, then assign IDs
    rng.shuffle(raw_items)
    records = []
    for i, item in enumerate(raw_items, 1):
        records.append({
            "id": f"physics-{i:05d}",
            "messages": item["messages"],
            "kind": "normal",
            "source": "authored-a1",
            "meta": item["meta"],
        })
    return records


def main() -> None:
    records = generate_physics()
    out = AUTHORED_DIR / "physics.jsonl"
    write_jsonl(out, records)
    n_num = sum(1 for r in records if r["meta"]["numeric"])
    n_2t = sum(1 for r in records if len(r["messages"]) == 4)
    print(f"Wrote {len(records)} physics records ({n_num} numeric, {len(records)-n_num} conceptual, {n_2t} two-turn) -> {out}")


if __name__ == "__main__":
    main()
