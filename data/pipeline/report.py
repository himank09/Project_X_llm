"""C1 Part B step 7: data/MANIFEST.json and data/REPORT.md (all numbers computed here, from pipeline results)."""

from __future__ import annotations

import glob
import json
import os

from data.pipeline import core as C


def _read_json(path, default=None):
    return json.load(open(path)) if os.path.exists(path) else default


def write(P, sources, agg, p2, res3, res4, min_train_bytes, log) -> dict:
    per_src_dedup, contam_items = {}, {}
    for kind in p2.values():
        per_src_dedup.update(kind["per_source"])
        for s, items in kind["contam_items"].items():
            contam_items[s] = items
    out_stats, pii, pii_samples, doc_samples = {}, {}, {}, {}
    for r in res3:
        s = r["source"]
        st = out_stats.setdefault(s, {"train": {"docs": 0, "text_bytes": 0}, "val": {"docs": 0, "text_bytes": 0}})
        for split in ("train", "val"):
            for k in ("docs", "text_bytes"):
                st[split][k] += r["stats"][split][k]
        pc = pii.setdefault(s, {"email": 0, "phone": 0, "ip": 0})
        for k, v in r["pii"].items():
            pc[k] += v
        pii_samples.setdefault(s, []).extend(r["pii_samples"])
        doc_samples.setdefault(s, []).extend(r["doc_samples"])

    manifest = {"contract": "D1 + D1a", "sources": {}}
    for s in sources:
        raw_dir = os.path.join(P.raw, "stack_edu_ids" if s == "stack_edu" else s)
        verified = _read_json(os.path.join(raw_dir, "VERIFIED.json"), [])
        a = agg.get(s, {})
        d = per_src_dedup.get(s, {"exact_dup": 0, "near_dup": 0, "contamination": 0})
        entry = {
            "license": C.SOURCE_LICENSE[s][0], "attribution": C.SOURCE_LICENSE[s][1],
            "files": verified,
            "counts": {
                "raw_docs": a.get("n_in", 0), "raw_text_bytes": a.get("in_bytes", 0),
                "after_clean": a.get("n_clean", 0), "clean_drops": a.get("drops", {}),
                "exact_dup_dropped": d["exact_dup"], "near_dup_dropped": d["near_dup"],
                "contamination_dropped": d["contamination"],
            },
            "train": out_stats.get(s, {}).get("train"), "val": out_stats.get(s, {}).get("val"),
            "pii_replacements": pii.get(s),
            "parts": {sp: res4.get(f"{s}/{sp}", {}).get("parts", []) for sp in ("train", "val")},
        }
        if s == "stack_edu":
            entry["fetch_state"] = _read_json(os.path.join(P.raw, "stack_edu", "FETCH_STATE.json"))
            entry["files_stack_edu_ids"] = verified
        if s == "openstax":
            entry["book_licenses"] = _read_json(os.path.join(P.raw, "openstax", "licenses.json"), {})
            entry["excluded_books"] = _read_json(os.path.join(P.work, "openstax_excluded_books.json"), [])
        manifest["sources"][s] = entry

    stops = []
    for s, floor in min_train_bytes.items():
        if s in sources:
            got = manifest["sources"][s]["train"]["text_bytes"] if manifest["sources"][s]["train"] else 0
            if got < floor:
                stops.append(f"{s}: train text {got / 1e9:.3f} GB < minimum {floor / 1e9:.2f} GB")
    manifest["stop"] = stops
    # Which eval bank the decontamination ran against (requested by the C4 review). Fail closed if the bank
    # changed after phase 2 ran: the cached contamination results would then be stale.
    import hashlib
    p2_path = os.path.join(P.work, "phase2.json")
    if os.path.getmtime(P.eval_bank) > os.path.getmtime(p2_path):
        raise RuntimeError(f"eval bank {P.eval_bank} changed after phase 2 ({p2_path}); delete phase2.json and rerun")
    manifest["eval_bank_sha256"] = hashlib.sha256(open(P.eval_bank, "rb").read()).hexdigest()
    with open(os.path.join(P.data, "MANIFEST.json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True, ensure_ascii=False)

    L = ["# C1 Part B report (process)", "", "Every number below is computed by `data/pipeline/report.py` from pipeline results.", ""]
    L += ["## Counts per source and step", "",
          "| Source | Raw docs | Clean drops (short/long/non-English) | After clean | Clean loss | Exact dups | Near dups | Contaminated | Train docs | Train text | Val docs | Val text |",
          "|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for s in sources:
        e = manifest["sources"][s]
        c = e["counts"]
        dr = c["clean_drops"]
        loss = 1 - c["after_clean"] / c["raw_docs"] if c["raw_docs"] else 0
        tr, va = e["train"] or {"docs": 0, "text_bytes": 0}, e["val"] or {"docs": 0, "text_bytes": 0}
        L.append(f"| {s} | {c['raw_docs']:,} | {dr.get('too_short', 0):,} / {dr.get('too_long', 0):,} / {dr.get('not_english', 0):,} | "
                 f"{c['after_clean']:,} | {loss:.2%} | {c['exact_dup_dropped']:,} | {c['near_dup_dropped']:,} | "
                 f"{c['contamination_dropped']:,} | {tr['docs']:,} | {tr['text_bytes'] / 1e9:.3f} GB | {va['docs']:,} | {va['text_bytes'] / 1e6:.1f} MB |")
    L += ["", "## Minimum training text check", ""]
    for s, floor in min_train_bytes.items():
        if s in sources:
            got = (manifest["sources"][s]["train"] or {"text_bytes": 0})["text_bytes"]
            L.append(f"- {s}: {got / 1e9:.3f} GB vs minimum {floor / 1e9:.2f} GB: {'OK' if got >= floor else '**STOP**'}")
    L += ["", "## Contamination hits per source and eval item", ""]
    for s, items in sorted(contam_items.items()):
        L.append(f"- {s}: " + ", ".join(f"{k} ({v})" for k, v in sorted(items.items(), key=lambda kv: -kv[1])))
    if not contam_items:
        L.append("- none")
    L += ["", "## Personal-data replacements", ""]
    for s in sources:
        L.append(f"- {s}: {pii.get(s)}")
    L += ["", "### 20 before/after samples (deterministic pseudo-random)", ""]
    allp = sorted(x for v in pii_samples.values() for x in v)[:20]
    for _, did, before, after in allp:
        L += [f"- `{did}`", f"  - before: `{before!r}`", f"  - after: `{after!r}`"]
    L += ["", "## 10 random training documents per source (first 300 characters)", ""]
    for s in sources:
        L.append(f"### {s}")
        for _, did, text in sorted(doc_samples.get(s, []))[:10]:
            L.append(f"- `{did}`: {text!r}")
        L.append("")
    with open(os.path.join(P.data, "REPORT.md"), "w") as f:
        f.write("\n".join(L) + "\n")
    log("phase5 wrote MANIFEST.json and REPORT.md" + (f"; STOP: {stops}" if stops else ""))
    if stops:
        raise SystemExit("STOP: minimum training text not met: " + "; ".join(stops))
    return {"sources": list(sources), "stop": stops}
