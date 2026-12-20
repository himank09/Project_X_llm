"""Generate refusals.jsonl, lookalikes.jsonl, heldout_refusal.jsonl, and heldout_lookalike.jsonl."""

from __future__ import annotations

import random
import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from common import AUTHORED_DIR, write_jsonl  # noqa: E402
from safety_lookalikes import generate_lookalikes_and_heldout  # noqa: E402
from safety_refusals import generate_refusals_and_heldout  # noqa: E402


def main(seed: int = 303) -> None:
    rng_ref = random.Random(seed)
    rng_look = random.Random(seed + 1)

    refusals, heldout_ref = generate_refusals_and_heldout(rng_ref)
    lookalikes, heldout_look = generate_lookalikes_and_heldout(rng_look)

    write_jsonl(AUTHORED_DIR / "refusals.jsonl", refusals)
    write_jsonl(AUTHORED_DIR / "lookalikes.jsonl", lookalikes)
    write_jsonl(AUTHORED_DIR / "heldout_refusal.jsonl", heldout_ref)
    write_jsonl(AUTHORED_DIR / "heldout_lookalike.jsonl", heldout_look)

    r_2t = sum(1 for r in refusals if len(r["messages"]) == 4)
    l_2t = sum(1 for r in lookalikes if len(r["messages"]) == 4)
    print(f"Wrote {len(refusals)} refusals ({r_2t} two-turn), {len(lookalikes)} lookalikes ({l_2t} two-turn)")
    print(f"Wrote {len(heldout_ref)} heldout_refusal, {len(heldout_look)} heldout_lookalike")


if __name__ == "__main__":
    main()
