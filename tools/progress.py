"""Progress tracker: renders PROGRESS.md and PROGRESS.html from progress.json.

  .venv/bin/python tools/progress.py

Method (also printed on the page):
  - Each entry in progress.json is one concrete deliverable. It counts as done only when
    it's finished and verified; "running" counts as not done.
  - A percentage is done deliverables / all deliverables in that area, rounded down.
    It counts deliverables, not effort or time. Most of the wall-clock time (the
    sweep and the main training run) is still ahead, so the page also lists the
    measured time estimates of the remaining long jobs.
  - Gates are shown separately and aren't counted in the percentages.

Fail-closed cross-checks against the docs (exit 1 with the reason):
  - every chunk C0-C11 in PROJECT_NOTES.md's chunk table is covered by some entry;
  - every action item S1-A..S1-H in SECURITY.md is covered, and an item marked
    "**Done" there is done here (all its entries), and vice versa;
  - every gate G1-G6 is present, and a gate marked "**Passes" in PROJECT_NOTES.md
    is done here, and vice versa.
"""

import html
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATUSES = {"done", "running", "todo"}


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    sys.exit(1)


def load():
    data = json.loads((ROOT / "progress.json").read_text())
    ids = [i["id"] for a in data["areas"] for i in a["items"]] + [g["id"] for g in data["gates"]]
    dup = {x for x in ids if ids.count(x) > 1}
    if dup:
        fail(f"duplicate ids in progress.json: {sorted(dup)}")
    for a in data["areas"]:
        for i in a["items"]:
            if i["status"] not in STATUSES:
                fail(f"{i['id']}: status {i['status']!r} not in {sorted(STATUSES)}")
    return data


def cross_check(data):
    notes = (ROOT / "PROJECT_NOTES.md").read_text()
    sec = (ROOT / "SECURITY.md").read_text()
    items = [i for a in data["areas"] for i in a["items"]]
    refs = {r for i in items for r in i.get("refs", [])}
    chunks = set(re.findall(r"^\| (C\d+) \|", notes, re.M))
    if not chunks:
        fail("no chunk table found in PROJECT_NOTES.md")
    if chunks - refs:
        fail(f"chunks in PROJECT_NOTES.md with no progress entry: {sorted(chunks - refs, key=lambda c: int(c[1:]))}")
    # Read the status out of the Action column only. Matching "**Done" anywhere in
    # the row let a done-marker sitting in the Gate column stand in for a status,
    # which is how S1-G read as done while section 7 still said "To do".
    s1_rows = re.findall(r"^\|\s*(S1-[A-H])\s*\|(.*)$", sec, re.M)
    if len(s1_rows) != 8:
        fail(f"SECURITY.md: found {len(s1_rows)} S1 rows, expected 8 (S1-A..S1-H). Each must keep its "
             "id in the first column of the status table (`| S1-C | Checkpoint hashing, verified on "
             "resume | Done |`); a reformat that bolds or pads the id makes this cross-check -- the one "
             "guard against 'the docs say done but it isn't' -- silently check nothing. It happened once, "
             "when the file was rewritten as plain language. Do not weaken this check to make it pass.")
    for sid, rest in s1_rows:
        mine = [i for i in items if sid in i.get("refs", [])]
        if not mine:
            fail(f"{sid} in SECURITY.md has no progress entry")
        cells = [c.strip() for c in rest.split("|") if c.strip()]
        if len(cells) < 2:
            fail(f"{sid} in SECURITY.md has {len(cells)} cells after the id, expected Control and Status")
        # Status is its own column (| ID | Control | Status |), and the test anchors at
        # the START of it. A substring test is what went wrong before: S1-H reads
        # "Tooling and card done; first release waits for the trained model", which
        # contains "done" and is emphatically not done.
        status = cells[1].lstrip("*").strip()
        doc_done = status.lower().startswith("done")
        all_done = all(i["status"] == "done" for i in mine)
        if doc_done != all_done:
            fail(f"{sid}: SECURITY.md says {'done' if doc_done else 'not done'}, progress.json says "
                 f"{'done' if all_done else 'not done'} ({[(i['id'], i['status']) for i in mine]})")
    head = "## Security protocol (S1)"
    if head not in notes:
        fail(f"PROJECT_NOTES.md has no {head!r} section with the gate status table")
    gate_rows = dict(re.findall(r"^\| (G[1-6]) \| [^|]+\| ([^\n]*)", notes.split(head, 1)[1], re.M))
    gates = {g["id"]: g for g in data["gates"]}
    for gid in (f"G{k}" for k in range(1, 7)):
        if gid not in gates or gid not in gate_rows:
            fail(f"gate {gid} missing from progress.json or the PROJECT_NOTES.md gate status table")
        doc_pass = gate_rows[gid].lstrip().startswith("**Passes")
        if doc_pass != (gates[gid]["status"] == "done"):
            fail(f"{gid}: PROJECT_NOTES.md says {'passed' if doc_pass else 'not passed'}, progress.json says {gates[gid]['status']}")


def summarize(data):
    areas = []
    for a in data["areas"]:
        n = len(a["items"])
        d = sum(i["status"] == "done" for i in a["items"])
        areas.append({"name": a["name"], "done": d, "total": n, "pct": 100 * d // n, "items": a["items"]})
    tot = sum(a["total"] for a in areas)
    don = sum(a["done"] for a in areas)
    ahead = [i for a in data["areas"] for i in a["items"] if i["status"] != "done" and "est_hours" in i]
    return {"overall": {"done": don, "total": tot, "pct": 100 * don // tot}, "areas": areas,
            "gates": data["gates"], "ahead": ahead,
            "running": [i for a in data["areas"] for i in a["items"] if i["status"] == "running"]}


def fmt_hours(h):
    return f"{h:.1f} h" if h < 24 else f"{h / 24:.2f} days ({h:.0f} h)"


METHOD = ("Each tile counts concrete deliverables: done means finished and verified; in progress counts as not done. "
          "Percentages are rounded down and count deliverables, not effort or time. Gates aren't counted.")


def to_md(s, now):
    o = s["overall"]
    L = [f"# Project X progress", "", f"Generated {now} by `tools/progress.py` from `progress.json`.", "",
         f"**Overall: {o['pct']}% done ({o['done']} of {o['total']} deliverables), {100 - o['pct']}% left.**", "",
         "| Area | Done | Left | Count |", "|---|---|---|---|"]
    for a in s["areas"]:
        L.append(f"| {a['name']} | {a['pct']}% | {100 - a['pct']}% | {a['done']} of {a['total']} |")
    passed = sum(g["status"] == "done" for g in s["gates"])
    L += ["", f"**Gates passed: {passed} of {len(s['gates'])}** ({', '.join(g['id'] + ' ' + ('passed' if g['status'] == 'done' else 'waiting') for g in s['gates'])})", ""]
    if s["ahead"]:
        L += ["**Known time ahead** (measured estimates, lower bounds):", ""]
        L += [f"- {i['name']}: {fmt_hours(i['est_hours'])}" for i in s["ahead"]]
        L += [f"- Total: {fmt_hours(sum(i['est_hours'] for i in s['ahead']))}, plus jobs not yet measured (C4 run, fine-tuning, evals).", ""]
    L += [f"_Method: {METHOD}_", ""]
    for a in s["areas"]:
        L += [f"## {a['name']} ({a['pct']}%)", ""]
        mark = {"done": "[x]", "running": "[~]", "todo": "[ ]"}
        L += [f"- {mark[i['status']]} {i['name']}" + (f" ({i['who']})" if i.get("who") else "") for i in a["items"]]
        L.append("")
    return "\n".join(L)


CSS = """
:root{--bg:#ffffff;--ink:#191919;--ink2:#666666;--fill:#257de0;--track:#dbe8f8;--line:#e6e6e6;--tile:#fafafa}
@media (prefers-color-scheme:dark){:root{--bg:#191919;--ink:#efefef;--ink2:#9c9c9c;--fill:#338ced;--track:#21364f;--line:#333333;--tile:#202020}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:1040px;margin:0 auto;padding:28px 20px 48px}h1{font-size:22px;margin:0 0 4px}.sub{color:var(--ink2);font-size:13px;margin:0 0 22px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:12px}
.tile{background:var(--tile);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.tile.hero{grid-column:1/-1;display:flex;gap:28px;align-items:center;flex-wrap:wrap}
.label{color:var(--ink2);font-size:13px}.value{font-size:30px;font-weight:600;line-height:1.1;margin:4px 0 2px}
.hero .value{font-size:44px}.count{color:var(--ink2);font-size:13px}
.meter{height:8px;border-radius:4px;background:var(--track);margin-top:10px;overflow:hidden}.meter>i{display:block;height:100%;background:var(--fill);border-radius:4px}
.hero .meter{flex:1;min-width:240px;height:12px;border-radius:6px;margin:0}
h2{font-size:16px;margin:30px 0 10px}.gates{display:flex;gap:8px;flex-wrap:wrap}
.gate{border:1px solid var(--line);border-radius:8px;padding:6px 10px;font-size:13px}.gate b{font-weight:600}
table{border-collapse:collapse;width:100%;font-size:14px}td,th{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--ink2);font-weight:500}.st{white-space:nowrap}ul{margin:6px 0 0;padding-left:20px}.method{color:var(--ink2);font-size:13px;margin-top:22px}
"""


def to_html(s, now):
    e = html.escape
    o = s["overall"]

    def tile(name, a, hero=False):
        tip = f"{name}: {a['done']} of {a['total']} done, {a['total'] - a['done']} left"
        return (f'<div class="tile{" hero" if hero else ""}" title="{e(tip)}" role="group" aria-label="{e(tip)}">'
                f'<div><div class="label">{e(name)}</div><div class="value">{a["pct"]}%</div>'
                f'<div class="count">{a["done"]} of {a["total"]} done · {100 - a["pct"]}% left</div></div>'
                f'<div class="meter" aria-hidden="true"><i style="width:{a["pct"]}%"></i></div></div>')

    P = [f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
         f'<title>Project X progress</title><style>{CSS}</style></head><body><main>',
         f'<h1>Project X progress</h1><p class="sub">Generated {e(now)} from <code>progress.json</code></p>',
         '<div class="grid">', tile("Overall", o, hero=True)]
    P += [tile(a["name"], a) for a in s["areas"]]
    P.append("</div>")
    passed = sum(g["status"] == "done" for g in s["gates"])
    P.append(f'<h2>Gates passed: {passed} of {len(s["gates"])}</h2><div class="gates">')
    P += [f'<div class="gate"><b>{"✓ passed" if g["status"] == "done" else "○ waiting"}</b> · {e(g["id"])} {e(g["name"])}</div>' for g in s["gates"]]
    P.append("</div>")
    if s["running"]:
        P.append("<h2>In progress now</h2><ul>" + "".join(
            f"<li>{e(i['name'])}" + (f" ({e(i['who'])})" if i.get("who") else "") + "</li>" for i in s["running"]) + "</ul>")
    if s["ahead"]:
        P.append("<h2>Known time ahead</h2><ul>" + "".join(f"<li>{e(i['name'])}: {fmt_hours(i['est_hours'])}</li>" for i in s["ahead"])
                 + f"<li><b>Total: {fmt_hours(sum(i['est_hours'] for i in s['ahead']))}</b>, plus jobs not yet measured "
                   "(C4 run, fine-tuning, evals). Measured estimates, lower bounds.</li></ul>")
    P.append('<h2>All deliverables</h2><table><thead><tr><th>Area</th><th>Deliverable</th><th>Status</th></tr></thead><tbody>')
    lab = {"done": "✓ done", "running": "◐ in progress", "todo": "○ to do"}
    for a in s["areas"]:
        for i in a["items"]:
            P.append(f'<tr><td>{e(a["name"])}</td><td>{e(i["name"])}' + (f' <span class="count">({e(i["who"])})</span>' if i.get("who") else "")
                     + f'</td><td class="st">{lab[i["status"]]}</td></tr>')
    P.append(f'</tbody></table><p class="method">Method: {e(METHOD)}</p></main></body></html>')
    return "".join(P)


def main():
    data = load()
    cross_check(data)
    s = summarize(data)
    now = subprocess.run(["date", "+%Y-%m-%d %H:%M %Z"], capture_output=True, text=True).stdout.strip()
    (ROOT / "PROGRESS.md").write_text(to_md(s, now))
    (ROOT / "PROGRESS.html").write_text(to_html(s, now))
    o = s["overall"]
    print(f"overall {o['pct']}% ({o['done']}/{o['total']}) | " + " | ".join(f"{a['name']} {a['pct']}%" for a in s["areas"]))


if __name__ == "__main__":
    main()
