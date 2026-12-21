"""Check sft_data/authored/calc_recovery.jsonl against contract A2. Exits non-zero on any violation.

python -m sft_data.authored.tools.check_calc_recovery
"""

from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from calc.calc import calc  # noqa: E402
from sft_data.authored.tools.common import load_jsonl  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.sft.template import readable, render  # noqa: E402

PATH = ROOT / "sft_data" / "authored" / "calc_recovery.jsonl"
TOKENIZER = ROOT / "data" / "shards" / "tokenizer.json"
MAX_TOKENS = 900
TYPES = {"syntax", "notation", "division_by_zero", "domain", "overflow", "repeated_failure"}
TARGET = {"syntax": 45, "notation": 40, "division_by_zero": 30, "domain": 30, "overflow": 30, "repeated_failure": 25}


def main() -> int:
    rows = load_jsonl(PATH)
    tok = Tokenizer.load(str(TOKENIZER))
    problems: list[str] = []
    counts = collections.Counter()
    lengths = []

    def bad(rid, msg):
        problems.append(f"{rid}: {msg}")

    for i, row in enumerate(rows, 1):
        rid = row.get("id")
        if rid != f"calcrec-{i:05d}":
            bad(rid, f"id should be calcrec-{i:05d}")
        if set(row) != {"id", "messages", "kind", "source", "meta"}:
            bad(rid, f"keys {sorted(row)}")
        if row.get("kind") != "normal" or row.get("source") != "authored-a2":
            bad(rid, "kind/source")
        meta = row.get("meta", {})
        et, rec = meta.get("error_type"), meta.get("recovery")
        if et not in TYPES or rec not in ("reformulate", "no_tool"):
            bad(rid, f"meta error_type/recovery {et!r}/{rec!r}")
        counts[et] += 1
        try:
            ids, _ = render(tok, row["messages"])
        except Exception as e:  # noqa: BLE001  any refusal by the template is a violation
            bad(rid, f"template refused it: {e}")
            continue
        lengths.append(len(ids))
        if len(ids) > MAX_TOKENS:
            bad(rid, f"{len(ids)} tokens > {MAX_TOKENS}")
        steps = [x for x in row["messages"][-1]["content"] if isinstance(x, dict)]
        failed = [s for s in steps if s.get("train") is False]
        trained = [s for s in steps if s.get("train") is not False]
        if not 1 <= len(failed) <= 2:
            bad(rid, f"{len(failed)} failed steps; need 1 or 2")
        if any(calc(s["calc"]) != "error" for s in failed):
            bad(rid, "a train:false step doesn't evaluate to error")
        if et == "repeated_failure" and len(failed) != 2:
            bad(rid, "repeated_failure needs exactly 2 failed steps")
        first_fail = steps.index(failed[0]) if failed else 0
        if any(steps.index(s) < first_fail for s in trained):
            bad(rid, "a trained step comes before the first failure")
        if any(calc(s["calc"]) == "error" for s in trained):
            bad(rid, "a trained step evaluates to error")
        if rec == "reformulate":
            if not trained:
                bad(rid, "reformulate row has no trained step after the failure")
            elif calc(meta.get("answer_expr", "")) != calc(trained[-1]["calc"]):
                bad(rid, "answer_expr doesn't match the last trained step")
        text = "".join(x for x in row["messages"][-1]["content"] if isinstance(x, str))
        if "Answer:" not in text:
            bad(rid, "no closing Answer line")
        if "error" not in text.lower():
            bad(rid, "the assistant never says the call errored")
    prompts = [r["messages"][0]["content"] for r in rows]
    dupes = [p for p, n in collections.Counter(prompts).items() if n > 1]
    if dupes:
        problems.append(f"{len(dupes)} duplicate prompts")
    for t, want in TARGET.items():
        if abs(counts[t] - want) > 5:
            problems.append(f"{t}: {counts[t]} rows, target {want} +/- 5")

    print(f"rows: {len(rows)}")
    print("by error type: " + ", ".join(f"{t} {counts[t]}" for t in sorted(TYPES)))
    print("by recovery: " + ", ".join(f"{k} {v}" for k, v in
                                      collections.Counter(r["meta"]["recovery"] for r in rows).items()))
    if lengths:
        print(f"tokens per row: min {min(lengths)}, median {sorted(lengths)[len(lengths) // 2]}, max {max(lengths)}")
    if "--show" in sys.argv:
        for r in rows[:: max(1, len(rows) // 6)][:6]:
            ids, _ = render(tok, r["messages"])
            print(f"\n--- {r['id']} ({r['meta']['error_type']}) ---\n{readable(tok, ids)}")
    if problems:
        print(f"FAILED: {len(problems)} problem(s)")
        for p in problems[:40]:
            print("  " + p)
        return 1
    print("PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
