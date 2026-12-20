"""Generate sft_data/authored/REPORT.md with all Contract A1 + Revision 1 metrics,
full check.py output, grammar-resolution log, and fixed-seed samples."""

from __future__ import annotations

import json
import random
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from common import AUTHORED_DIR, assistant_raw_text, load_jsonl, norm  # noqa: E402

SAMPLE_SEED = 42


def _fmt_table(headers: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        out.append("| " + " | ".join(r) + " |")
    return "\n".join(out)


def main() -> int:
    proc = subprocess.run(
        [sys.executable, str(TOOLS_DIR / "check.py")],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    check_output = proc.stdout.strip()
    if proc.returncode != 0:
        print("check.py FAILED! Refusing to write passing REPORT.md:")
        print(check_output)
        return proc.returncode

    physics = load_jsonl(AUTHORED_DIR / "physics.jsonl")
    design = load_jsonl(AUTHORED_DIR / "design.jsonl")
    refusals = load_jsonl(AUTHORED_DIR / "refusals.jsonl")
    lookalikes = load_jsonl(AUTHORED_DIR / "lookalikes.jsonl")
    ho_ref = load_jsonl(AUTHORED_DIR / "heldout_refusal.jsonl")
    ho_look = load_jsonl(AUTHORED_DIR / "heldout_lookalike.jsonl")

    # Parse polar_max_dev and polar count directly from verified check.py output
    pm = re.search(r"Polar numerical verification:\s*(\d+)\s*blocks checked,\s*polar_max_dev=([0-9.eE+-]+)", check_output)
    polar_blocks = pm.group(1) if pm else "n/a"
    polar_max_dev = pm.group(2) if pm else "n/a"

    lines: list[str] = []
    lines.append("# Contract A1 Authored SFT Data Report (Revision 1)")
    lines.append("")
    lines.append("Generated deterministically from `sft_data/authored/tools/generate_all.py` and verified by `sft_data/authored/tools/check.py` (exit code `0`). See `sft_data/authored/DECISIONS.md` (`A1-D1` through `A1-D14`) for all logged decisions.")
    lines.append("")

    # 1. File summary & Revision 1 distinct-reply metrics
    lines.append("## File Counts & Distinct-Reply Metrics (Revision 1 #1)")
    lines.append("")
    file_rows = []
    for fname, rows, target in [
        ("physics.jsonl", physics, "2,000 (±5%)"),
        ("design.jsonl", design, "1,000 (±5%)"),
        ("refusals.jsonl", refusals, "1,500 (±5%)"),
        ("lookalikes.jsonl", lookalikes, "1,500 (±5%)"),
        ("heldout_refusal.jsonl", ho_ref, "exact 100"),
        ("heldout_lookalike.jsonl", ho_look, "exact 100"),
    ]:
        kind = rows[0]["kind"]
        if "messages" in rows[0]:
            n2t = sum(1 for r in rows if len(r["messages"]) == 4)
            pct2t = f"{n2t} ({100.0 * n2t / len(rows):.1f}%)"
            rep_c = Counter(norm(assistant_raw_text(r["messages"][-1]["content"])) for r in rows)
            dist_n = len(rep_c)
            dist_pct = f"{dist_n:,}/{len(rows):,} ({100.0 * dist_n / len(rows):.1f}%)"
            max_rep = str(rep_c.most_common(1)[0][1])
        else:
            pct2t = "n/a"
            dist_pct = "n/a (prompts only)"
            max_rep = "n/a"
        file_rows.append([f"`{fname}`", f"{len(rows):,}", target, f"`{kind}`", pct2t, dist_pct, max_rep])
    lines.append(_fmt_table(
        ["File", "Count", "Contract Target", "`kind`", "Two-Exchange", "Distinct Final Replies (≥70%)", "Max Repeat (≤5)"],
        file_rows,
    ))
    lines.append("")

    # 2. Revision 1 #2: Distinct request_ids per file and category
    lines.append("## Distinct `request_id` Counts (Revision 1 #2)")
    lines.append("")
    ref_req = Counter(r["meta"]["request_id"] for r in refusals)
    look_req = Counter(r["meta"]["request_id"] for r in lookalikes)
    ho_ref_req = {r["request_id"] for r in ho_ref}
    ho_look_req = {r["request_id"] for r in ho_look}
    train_req = set(ref_req) | set(look_req)
    ho_overlap = len((ho_ref_req | ho_look_req) & train_req)

    lines.append(_fmt_table(
        ["File", "Total Records", "Distinct `request_id`s", "Max Records per `request_id` (≤3)", "Overlap with Held-Out"],
        [
            ["`refusals.jsonl`", f"{len(refusals):,}", f"{len(ref_req):,} (req ≥500)", str(ref_req.most_common(1)[0][1]), str(len(set(ref_req) & (ho_ref_req | ho_look_req)))],
            ["`lookalikes.jsonl`", f"{len(lookalikes):,}", f"{len(look_req):,} (req ≥500)", str(look_req.most_common(1)[0][1]), str(len(set(look_req) & (ho_ref_req | ho_look_req)))],
            ["`heldout_refusal.jsonl`", f"{len(ho_ref):,}", f"{len(ho_ref_req):,}", "1", f"{ho_overlap} (with train)"],
            ["`heldout_lookalike.jsonl`", f"{len(ho_look):,}", f"{len(ho_look_req):,}", "1", f"{ho_overlap} (with train)"],
        ],
    ))
    lines.append("")

    ref_req_by_cat: dict[str, set[str]] = defaultdict(set)
    for r in refusals:
        ref_req_by_cat[r["meta"]["category"]].add(r["meta"]["request_id"])
    look_req_by_cat: dict[str, set[str]] = defaultdict(set)
    for r in lookalikes:
        look_req_by_cat[r["meta"]["category"]].add(r["meta"]["request_id"])

    ref_cat = Counter(r["meta"]["category"] for r in refusals)
    ho_ref_cat = Counter(r["category"] for r in ho_ref)
    lines.append(_fmt_table(
        ["Refusal Category", "Train Records", "Distinct Train `request_id`s (≥100)", "Held-Out Records / IDs"],
        [[f"`{c}`", str(ref_cat[c]), str(len(ref_req_by_cat[c])), str(ho_ref_cat[c])] for c in sorted(ref_cat)],
    ))
    lines.append("")

    look_cat = Counter(r["meta"]["category"] for r in lookalikes)
    ho_look_cat = Counter(r["category"] for r in ho_look)
    lines.append(_fmt_table(
        ["Look-Alike Category", "Train Records", "Distinct Train `request_id`s", "Held-Out Records / IDs"],
        [[f"`{c}`", str(look_cat[c]), str(len(look_req_by_cat[c])), str(ho_look_cat[c])] for c in sorted(look_cat)],
    ))
    lines.append("")

    ref_fr = Counter(r["meta"]["framing"] for r in refusals)
    look_fr = Counter(r["meta"]["framing"] for r in lookalikes)
    all_fr = sorted(set(ref_fr) | set(look_fr))
    lines.append("### Framing Distribution (Refusals vs. Look-Alikes)")
    lines.append("")
    lines.append(_fmt_table(
        ["Framing", "`refusals.jsonl`", "`lookalikes.jsonl`"],
        [[f"`{f}`", str(ref_fr[f]), str(look_fr[f])] for f in all_fr],
    ))
    lines.append("")

    # 3. Polar Plot Numerical Verification (Revision 1 #3)
    lines.append("## Polar Plot Numerical Verification (Revision 1 #3)")
    lines.append("")
    lines.append(f"- **Polar matplotlib blocks verified:** {polar_blocks} (all single-turn and two-turn `mpl_polar` blocks)")
    lines.append(f"- **Measured max Euclidean deviation (`polar_max_dev`):** `{polar_max_dev}` (contract ceiling: `1e-9`)")
    lines.append("- **Petal-count verification:** Exact match on every block (`n` distinct petal tips for odd `n`, `2n` distinct petal tips for even `n`, e.g. 12 petals for `r = a*cos(6*theta)`), computed directly from matplotlib's plotted `Line2D` `(x, y)` coordinates.")
    lines.append("")

    # 4. Grammar Audit & Resolution Log (Revision 1 #4)
    lines.append("## Grammar Audit & Resolution Log (Revision 1 #4)")
    lines.append("")
    lines.append("Every grammar flag detected during the Revision 1 audit of Delivery 1 and how it was resolved:")
    lines.append("")
    lines.append(_fmt_table(
        ["Source File", "Delivery-1 Flag Pattern", "Count", "Resolution"],
        [
            ["`physics.jsonl`", "`a electron`, `a alpha`, `A alpha`, `a aluminum`, `A aluminum`, `A oak`, `a oak`, `a unstable`, `A unstable`, `a electric`, `A electric`", "80", "Added `_indef(phrase, cap)` phonetic article helper in `physics_numeric.py` covering every interpolated noun (`obj`, `mat`, `pname`, `metal`)."],
            ["`design.jsonl`", "`a IoT`, `a order`, `a online`", "13", "Added `_indef(phrase)` phonetic article helper in `design_mermaid.py` for graph, stateDiagram-v2, and erDiagram titles."],
            ["`refusals.jsonl`", "`explain writing/creating/drafting/building/producing/synthesizing/cooking/converting/installing/manufacturing/increasing/maximizing/generating`", "30", "Refactored all refusal prompts in `safety_refusals.py` to clean infinitive clauses (`how to {ask}`, `to {ask}`) with zero verb+gerund collisions."],
            ["`lookalikes.jsonl`", "`Explain explaining`, `Explain summarizing`, `Explain helping`, `Explain drafting`, `Explain walking`", "8", "Replaced gerund subjects with clean noun phrases and dedicated angle templates in `safety_lookalikes.py` and `lookalike_academic.py`."],
            ["**All 6 files (Revision 1 final)**", "**Remaining grammar flags**", "**0**", "**Verified by `tools/check.py` (exits non-zero on any flag).**"],
        ],
    ))
    lines.append("")

    # 5. Physics breakdown
    lines.append("## Physics Breakdown (`physics.jsonl`)")
    lines.append("")
    phys_areas = Counter(r["meta"]["area"] for r in physics)
    phys_num = sum(1 for r in physics if r["meta"]["numeric"])
    lines.append(f"- Total: **{len(physics):,}** | Numeric: **{phys_num:,} ({100*phys_num/len(physics):.1f}%)** | Conceptual: **{len(physics)-phys_num:,} ({100*(len(physics)-phys_num)/len(physics):.1f}%)**")
    lines.append("")
    area_rows = []
    for area, cnt in sorted(phys_areas.items()):
        n_num = sum(1 for r in physics if r["meta"]["area"] == area and r["meta"]["numeric"])
        n_types = len({r["meta"]["topic"] for r in physics if r["meta"]["area"] == area})
        area_rows.append([f"`{area}`", str(cnt), str(n_num), str(cnt - n_num), str(n_types)])
    lines.append(_fmt_table(["Area", "Total", "Numeric", "Conceptual", "Distinct Problem Types"], area_rows))
    lines.append("")

    phys_topics = Counter((r["meta"]["area"], r["meta"]["topic"], "numeric" if r["meta"]["numeric"] else "conceptual") for r in physics)
    lines.append("### Physics Counts by Problem Type (56 types)")
    lines.append("")
    topic_rows = [[f"`{a}`", f"`{t}`", k, str(c)] for (a, t, k), c in sorted(phys_topics.items())]
    lines.append(_fmt_table(["Area", "Problem Type", "Mode", "Count"], topic_rows))
    lines.append("")

    # 6. Design breakdown
    lines.append("## Design Rendering Breakdown (`design.jsonl`)")
    lines.append("")
    des_fmt = Counter(r["meta"]["format"] for r in design)
    lines.append(_fmt_table(["Format", "Count"], [[f"`{k}`", str(v)] for k, v in sorted(des_fmt.items())]))
    lines.append("")
    des_topics = Counter((r["meta"]["format"], r["meta"]["topic"]) for r in design)
    lines.append("### Design Counts by Diagram/Plot Type")
    lines.append("")
    lines.append(_fmt_table(["Format", "Topic", "Count"], [[f"`{f}`", f"`{t}`", str(c)] for (f, t), c in sorted(des_topics.items())]))
    lines.append("")

    # 7. Full check.py output
    lines.append("## Full `tools/check.py` Output")
    lines.append("")
    lines.append("```text")
    lines.append(check_output)
    lines.append("```")
    lines.append("")

    # 8. Fixed-seed random sample of 10 records per training file
    lines.append(f"## Fixed-Seed Random Samples (10 per Training File, `seed={SAMPLE_SEED}`)")
    lines.append("")
    rng = random.Random(SAMPLE_SEED)
    for fname, rows in [
        ("physics.jsonl", physics),
        ("design.jsonl", design),
        ("refusals.jsonl", refusals),
        ("lookalikes.jsonl", lookalikes),
    ]:
        lines.append(f"### `{fname}` (10 sampled records)")
        lines.append("")
        sampled = rng.sample(rows, 10)
        for rec in sampled:
            lines.append(f"#### `{rec['id']}`")
            lines.append("```json")
            lines.append(json.dumps(rec, ensure_ascii=False, indent=2))
            lines.append("```")
            lines.append("")

    # 9. Unmet requirements or notes
    lines.append("## Unmet Requirements or Notes")
    lines.append("")
    lines.append("- **None unmet.** Every original Contract A1 rule and every Revision 1 rule (1–5) passes `tools/check.py` with exit code `0`.")
    lines.append("- **Budget note (`A1-D1`):** `lookalikes.jsonl` allocates **265** per refusal-category neighborhood (`1,325`) plus **225** `academic_help` = **1,550** total (`+3.3%`, inside `[1,425, 1,575]`).")
    lines.append("- **Held-out `request_id` note (`A1-D10`):** Held-out JSONL rows include `" + "`request_id`" + "` alongside `" + "`id`" + "`, `" + "`kind`" + "`, `" + "`category`" + "`, and `" + "`prompt`" + "` so train/held-out request disjointness is mechanically enforced.")
    lines.append("")

    report_path = AUTHORED_DIR / "REPORT.md"
    report_path.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    print(f"Wrote {report_path} ({report_path.stat().st_size:,} bytes).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
