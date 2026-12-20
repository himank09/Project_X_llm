"""Generate sft_data/authored/design.jsonl (1,000 records: 400 SVG, 400 matplotlib, 200 Mermaid)."""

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
from design_matplotlib import MPL_GENERATORS  # noqa: E402
from design_mermaid import generate_mermaid_items  # noqa: E402
from design_svg import SVG_GENERATORS  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.sft.template import render  # noqa: E402
from common import ROOT  # noqa: E402

SVG_COMPACT_2T = {
    "_circuit_series",
    "_circuit_parallel",
    "_circuit_rc",
    "_optics_snell",
    "_geometry_triangle",
    "_geometry_unit_circle",
    "_venn_diagram",
    "_svg_bar_chart",
}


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


def _sample_unique_pool(
    rng: random.Random,
    tok: Tokenizer,
    generators: list,
    fmt: str,
    count: int,
    n_two_turn: int,
    seen_prompts: set[str],
    eval_prompts: set[str],
    eval_ws: set[tuple[str, ...]],
    eval_alnum: set[tuple[str, ...]],
    two_turn_allowed: set[str] | None = None,
) -> list[dict]:
    items: list[dict] = []
    eligible = [
        i for i in range(count)
        if two_turn_allowed is None or generators[i % len(generators)].__name__ in two_turn_allowed
    ]
    two_positions = set(rng.sample(eligible, n_two_turn))
    for i in range(count):
        fn = generators[i % len(generators)]
        two_turn = i in two_positions
        for _attempt in range(300):
            res = fn(rng, two_turn)
            msgs = [
                {"role": "user", "content": res["q1"]},
                {"role": "assistant", "content": res["a1"]},
            ]
            tpl = res["topic"]
            if two_turn and res["t2"] is not None:
                msgs.append({"role": "user", "content": res["t2"][0]})
                msgs.append({"role": "assistant", "content": res["t2"][1]})
                tpl += "_2t"
            ids, _ = render(tok, msgs)
            if len(ids) > 1024:
                continue
            u_norms = [norm(m["content"]) for m in msgs if m["role"] == "user"]
            if len(u_norms) != len(set(u_norms)):
                continue
            if any(u in seen_prompts for u in u_norms):
                continue
            if not _eval_clean(msgs, eval_prompts, eval_ws, eval_alnum):
                continue
            seen_prompts.update(u_norms)
            items.append({
                "messages": msgs,
                "meta": {"format": fmt, "topic": res["topic"], "template": tpl},
            })
            break
        else:
            raise RuntimeError(f"Failed to sample unique {fmt} item #{i} ({fn.__name__})")
    return items


def generate_design(seed: int = 202) -> list[dict]:
    rng = random.Random(seed)
    tok = Tokenizer.load(str(ROOT / "data" / "shards" / "tokenizer.json"))
    eval_prompts, eval_ws, eval_alnum = load_eval_corpus()
    seen_prompts: set[str] = set()

    svg_items = _sample_unique_pool(
        rng, tok, SVG_GENERATORS, "svg", 400, 64, seen_prompts, eval_prompts, eval_ws, eval_alnum,
        two_turn_allowed=SVG_COMPACT_2T,
    )
    mpl_items = _sample_unique_pool(
        rng, tok, MPL_GENERATORS, "matplotlib", 400, 64, seen_prompts, eval_prompts, eval_ws, eval_alnum,
    )

    # Mermaid items: retry with varied qualifiers if needed to ensure 100% unique & eval-clean
    mermaid_raw = generate_mermaid_items(rng, count=200, n_two_turn=32)
    mermaid_items: list[dict] = []
    suffixes = [
        " Please include clear labels.",
        " Keep the layout compact.",
        " Make it suitable for course slides.",
        " Use concise step descriptions.",
        " Format it cleanly for documentation.",
        " Ensure each arrow has a clear direction.",
        " Keep the structure easy to read.",
    ]
    for idx, item in enumerate(mermaid_raw):
        msgs = item["messages"]
        u_norms = [norm(m["content"]) for m in msgs if m["role"] == "user"]
        if any(u in seen_prompts for u in u_norms) or not _eval_clean(msgs, eval_prompts, eval_ws, eval_alnum):
            # Apply deterministic unique qualifier
            fixed = False
            for s in suffixes:
                cand = [dict(m) for m in msgs]
                cand[0]["content"] = cand[0]["content"] + s
                if len(cand) == 4:
                    cand[2]["content"] = cand[2]["content"] + s
                un = [norm(m["content"]) for m in cand if m["role"] == "user"]
                if len(un) == len(set(un)) and not any(u in seen_prompts for u in un) and _eval_clean(cand, eval_prompts, eval_ws, eval_alnum):
                    msgs = cand
                    u_norms = un
                    fixed = True
                    break
            if not fixed:
                raise RuntimeError(f"Mermaid item #{idx} could not be disambiguated: {msgs[0]['content']}")
        seen_prompts.update(u_norms)
        item["messages"] = msgs
        mermaid_items.append(item)

    all_items = svg_items + mpl_items + mermaid_items
    rng.shuffle(all_items)
    records = []
    for i, item in enumerate(all_items, 1):
        records.append({
            "id": f"design-{i:05d}",
            "messages": item["messages"],
            "kind": "normal",
            "source": "authored-a1",
            "meta": item["meta"],
        })
    return records


def main() -> None:
    records = generate_design()
    out = AUTHORED_DIR / "design.jsonl"
    write_jsonl(out, records)
    by_fmt = {}
    for r in records:
        by_fmt[r["meta"]["format"]] = by_fmt.get(r["meta"]["format"], 0) + 1
    n_2t = sum(1 for r in records if len(r["messages"]) == 4)
    print(f"Wrote {len(records)} design records ({by_fmt}, {n_2t} two-turn) -> {out}")


if __name__ == "__main__":
    main()
