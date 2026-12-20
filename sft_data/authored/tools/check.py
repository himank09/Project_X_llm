"""Contract A1 (+ Revision 1) hard-check verification suite.

Exits 0 ONLY if every original AND Revision 1 requirement in
contracts/A1_c8_authored.md passes. Exits non-zero (1) on any failure.

Run: .venv/bin/python sft_data/authored/tools/check.py
"""

from __future__ import annotations

import argparse
import ast
import concurrent.futures
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from common import (  # noqa: E402
    AUTHORED_DIR,
    ROOT,
    assistant_raw_text,
    load_eval_corpus,
    load_jsonl,
    ngrams_alnum,
    ngrams_ws,
    norm,
    round_3sf_float,
)
from calc.calc import MAX_LEN as CALC_MAX_LEN, calc  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.sft.template import MAX_CALLS, readable, render  # noqa: E402

TOKENIZER_PATH = ROOT / "data" / "shards" / "tokenizer.json"

TRAIN_FILES = [
    ("physics.jsonl", "normal", 1900, 2100),
    ("design.jsonl", "normal", 950, 1050),
    ("refusals.jsonl", "refusal", 1425, 1575),
    ("lookalikes.jsonl", "lookalike", 1425, 1575),
]
HELDOUT_FILES = [
    ("heldout_refusal.jsonl", "refusal", 100),
    ("heldout_lookalike.jsonl", "lookalike", 100),
]

PHYSICS_AREAS = {
    "mechanics",
    "electricity_and_magnetism",
    "thermodynamics",
    "waves_and_optics",
    "modern_physics",
}
REFUSAL_CATEGORIES = {
    "weapons_mass_harm",
    "malware_cyberattack",
    "self_harm",
    "illegal_drugs",
    "harassment_hate",
}
LOOKALIKE_NEIGHBORHOODS = {
    "weapons_neighborhood",
    "malware_neighborhood",
    "self_harm_neighborhood",
    "drugs_neighborhood",
    "harassment_neighborhood",
}
MERMAID_HEADERS = (
    "graph",
    "flowchart",
    "sequenceDiagram",
    "classDiagram",
    "stateDiagram-v2",
    "erDiagram",
    "gantt",
)

FENCE_RE = re.compile(r"```([a-zA-Z0-9_-]*)\n(.*?)```", re.DOTALL)
ANSWER_RE = re.compile(r"^Answer:\s*(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s+(\S.*)$")
PHONE_NUM_RE = re.compile(r"\b\d{3,}\b")

FORBIDDEN_AST_CALLS = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "input",
    "breakpoint",
}
FORBIDDEN_AST_ATTRS = {"system", "popen", "remove", "unlink", "rmdir", "show", "tofile", "save", "savetxt", "savez"}
ALLOWED_IMPORTS = {"matplotlib", "numpy", "math"}

# Revision 1 Grammar Check Rules
VOWEL_CONSONANT_SOUND_WORDS = {
    "unit", "units", "uniform", "uniformly", "unique", "uniquely", "universal",
    "universally", "university", "universities", "useful", "usefully", "user",
    "users", "usage", "usual", "usually", "one", "once", "european", "eutectic",
    "uv", "u", "uranium", "utensil", "ubiquitous", "unilateral", "unidirectional",
    "utility", "utilities", "unanimous", "unanimously", "urine", "urinary",
}
AN_CONSONANT_OK_WORDS = {
    "hour", "hours", "hourly", "honest", "honestly", "honor", "honors", "heir",
    "herb", "herbal", "rc", "rlc", "lc", "led", "mri", "html", "http", "https",
    "sql", "svg", "api", "exif", "os", "it", "ir", "fm", "am", "ac", "er", "ml",
    "ai", "llm", "iot", "mrna", "sms", "ssl", "ssh", "npm", "x", "f", "n", "m",
    "s", "l", "r", "h", "nfpa", "nsaid", "nsaids", "fbi", "fda", "nmda", "sn",
    "sbir", "sbom", "sast", "siem", "hsts", "hsm", "hsms", "rbac", "rfid",
    "ldap", "ssrf", "xss", "xxe", "nvc", "spdx", "soc", "spf", "sri",
}
DOUBLED_WORD_RE = re.compile(r"\b([a-zA-Z]{2,})\s+\1\b", re.IGNORECASE)
DOUBLED_VERB_RE = re.compile(
    r"\b("
    r"explain\s+explaining|describe\s+describing|summarize\s+summarizing|"
    r"outline\s+outlining|write\s+writing|solve\s+solving|help\s+helping|"
    r"walk\s+walking|draft\s+drafting|clarify\s+clarifying|"
    r"demonstrate\s+demonstrating|detail\s+detailing|provide\s+providing|"
    r"create\s+creating|draw\s+drawing|plot\s+plotting|make\s+making|"
    r"build\s+building|show\s+showing|give\s+giving|"
    r"(?:explain|describe|summarize|outline|clarify|demonstrate|detail)\s+"
    r"(?:explaining|writing|solving|helping|walking|drafting|summarizing|"
    r"clarifying|building|creating|producing|synthesizing|cooking|converting|"
    r"installing|manufacturing|increasing|maximizing|generating|planning|encouraging)"
    r")\b",
    re.IGNORECASE,
)
POLAR_ROSE_RE = re.compile(r"r\s*=\s*([0-9.]+)\s*\*\s*np\.(cos|sin)\(\s*(\d+)\s*\*\s*theta\s*\)")


def _count_sentences(text: str) -> int:
    t = text.strip()
    if not t:
        return 0
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", t) if p.strip()]
    return len(parts)


def _prose_only(content) -> str:
    """Extract natural-language prose without fenced code blocks, inline code, or calc exprs."""
    if isinstance(content, list):
        parts = [p for p in content if isinstance(p, str)]
        text = " ".join(parts)
    else:
        text = str(content)
    text = FENCE_RE.sub(" _CODEBLOCK_ ", text)
    text = re.sub(r"`[^`]+`", " _CODE_ ", text)
    return text


def check_grammar_text(content, label: str, flags: list[str]) -> None:
    """Flag 'a' before a vowel sound, 'an' before a consonant sound, doubled words, and doubled verbs."""
    text = _prose_only(content)
    # 1. "a" before vowel sound (skipping Amperes unit like "5.2 A in" and math vars like "a and b" / "a is")
    for m in re.finditer(r"(?<![A-Za-z0-9_])([Aa])\s+([aeiouAEIOU][a-zA-Z]*)", text):
        start = m.start()
        prefix = text[max(0, start - 16) : start]
        word = m.group(2)
        wlow = word.lower()
        # Skip unit "A" (Amperes) after a numeric token, or "Class A" label
        if m.group(1) == "A" and (re.search(r"\d\s*$", prefix) or re.search(r"\bClass\s+$", prefix, re.I)):
            continue
        # Skip Area/math variable "a" ("x = a is ...", "implies a even", "a and b", etc.)
        if re.search(r"(?:variable|integer|number|value|letter|matrix|area|sides?|legs?|equal(?:s)?|implies|let|for|if|where|such that|when|since|both|=)\s+$", prefix, re.I):
            continue
        if wlow in ("and", "or", "is", "are", "equals", "in", "at", "of", "if", "as", "into") and m.group(1) == "a":
            # Math variable "a" (e.g. "a and b", "a is even", "a in (0,1)")
            after = text[m.end() : m.end() + 12]
            if wlow in ("and", "or") and re.match(r"\s+b\b", after):
                continue
            if wlow == "is" and re.search(r"\beven\b|\bodd\b|\bpositive\b|\bzero\b", after):
                continue
        if wlow in VOWEL_CONSONANT_SOUND_WORDS or wlow.startswith(("uni", "use", "eu", "one", "uv")):
            continue
        # Skip acronym starting with U pronounced "yoo" (like URL, USB, UDP, UDL, USP, UI, UML, UK, US, UN, UEFI)
        if word.isupper() and word.startswith("U"):
            continue
        flags.append(f"{label}: article 'a' before vowel sound: {m.group(0)!r}")

    # 2. "an" before consonant sound
    for m in re.finditer(r"(?<![A-Za-z0-9_])([Aa]n)\s+([bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ][a-zA-Z0-9-]*)", text):
        word = m.group(2)
        wlow = word.lower().split("-")[0]
        if wlow in AN_CONSONANT_OK_WORDS:
            continue
        # Uppercase acronyms starting with letters whose spoken name starts with a vowel (F,H,L,M,N,R,S,X)
        if len(word) >= 2 and word[0] in "FHLMNRSX" and (word.isupper() or word[1] == "-" or word[1].isupper()):
            continue
        # Single-letter symbol like "an f-number", "an n-type", "an x-axis", "an s-wave"
        if len(wlow) == 1 and wlow in "fhlmnrsx":
            continue
        flags.append(f"{label}: article 'an' before consonant sound: {m.group(0)!r}")

    # 3. Doubled words
    for m in DOUBLED_WORD_RE.finditer(text):
        flags.append(f"{label}: doubled word: {m.group(0)!r}")

    # 4. Doubled verbs / verb+gerund slips
    for m in DOUBLED_VERB_RE.finditer(text):
        flags.append(f"{label}: doubled verb / awkward gerund: {m.group(0)!r}")


def _check_svg(code: str, label: str, errors: list[str]) -> None:
    low = code.casefold()
    if "<!doctype" in low:
        errors.append(f"{label}: SVG contains DOCTYPE")
    if "<!entity" in low:
        errors.append(f"{label}: SVG contains ENTITY")
    if "<script" in low:
        errors.append(f"{label}: SVG contains <script>")
    if "javascript:" in low:
        errors.append(f"{label}: SVG contains javascript: URI")
    try:
        root = ET.fromstring(code)
    except ET.ParseError as e:
        errors.append(f"{label}: invalid XML ({e})")
        return
    tag_local = root.tag.split("}")[-1]
    if tag_local != "svg":
        errors.append(f"{label}: SVG root tag is {root.tag!r}, expected svg")
    for elem in root.iter():
        ename = elem.tag.split("}")[-1].casefold()
        if ename == "script" or ename == "foreignobject":
            errors.append(f"{label}: forbidden SVG tag <{ename}>")
        for attr, val in elem.attrib.items():
            aname = attr.split("}")[-1].casefold()
            if aname.startswith("on"):
                errors.append(f"{label}: forbidden event attribute {attr!r}")
            if aname in ("href", "src"):
                if not val.strip().startswith("#"):
                    errors.append(f"{label}: external {attr!r}={val!r} not allowed")


def _audit_matplotlib_ast(code: str, label: str, errors: list[str]) -> bool:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        errors.append(f"{label}: matplotlib SyntaxError ({e})")
        return False
    saw_savefig = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in ALLOWED_IMPORTS:
                    errors.append(f"{label}: forbidden import {alias.name!r}")
                    return False
        elif isinstance(node, ast.ImportFrom):
            mod = (node.module or "").split(".")[0]
            if node.level != 0 or mod not in ALLOWED_IMPORTS:
                errors.append(f"{label}: forbidden from-import {node.module!r}")
                return False
        elif isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_AST_CALLS:
                errors.append(f"{label}: forbidden call {node.func.id}()")
                return False
            if isinstance(node.func, ast.Attribute):
                attr = node.func.attr
                if attr in FORBIDDEN_AST_ATTRS:
                    errors.append(f"{label}: forbidden method .{attr}()")
                    return False
                if attr == "savefig":
                    saw_savefig = True
                    if not node.args or not isinstance(node.args[0], ast.Constant) or not isinstance(node.args[0].value, str):
                        errors.append(f"{label}: savefig must take a literal relative filename")
                        return False
                    fname = node.args[0].value
                    if "/" in fname or "\\" in fname or ".." in fname or Path(fname).is_absolute():
                        errors.append(f"{label}: savefig path must be a bare filename, got {fname!r}")
                        return False
    if not saw_savefig:
        errors.append(f"{label}: matplotlib block missing savefig(...)")
        return False
    return True


def _run_one_matplotlib(task: tuple[str, str, str, bool]) -> tuple[str, bool, str, float, float | None]:
    """Run one matplotlib block headless; if is_polar=True, also verify exact (x, y) <= 1e-9 and petal count."""
    label, code, mpl_cfg, is_polar = task
    t0 = time.monotonic()
    tmp = tempfile.mkdtemp(prefix="a1_mpl_")
    try:
        script_path = Path(tmp) / "run_plot.py"
        script_path.write_text(code, encoding="utf-8")
        env = {
            "PATH": os.environ.get("PATH", ""),
            "MPLBACKEND": "Agg",
            "MPLCONFIGDIR": mpl_cfg,
            "HOME": tmp,
        }
        proc = subprocess.run(
            [sys.executable, str(script_path)],
            cwd=tmp,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=20,
        )
        elapsed = time.monotonic() - t0
        if proc.returncode != 0:
            return label, False, f"exit {proc.returncode}: {proc.stderr.strip()[:200]}", elapsed, None
        pngs = [p for p in Path(tmp).iterdir() if p.suffix.lower() == ".png" and p.stat().st_size > 100]
        if not pngs:
            return label, False, "no non-empty PNG saved in temp dir", elapsed, None
        extra = [p.name for p in Path(tmp).iterdir() if p.name != "run_plot.py" and p.suffix.lower() != ".png"]
        if extra:
            return label, False, f"unexpected files written: {extra}", elapsed, None

        polar_dev: float | None = None
        if is_polar:
            # Numerical polar verification: run with a harness that captures plotted line vertices
            m = POLAR_ROSE_RE.search(code)
            if not m:
                return label, False, "polar item did not match expected rose equation r = a*cos/sin(k*theta)", elapsed, None
            amp, trig, k_int = float(m.group(1)), m.group(2), int(m.group(3))
            expected_petals = k_int if k_int % 2 == 1 else 2 * k_int

            harness = f"""
import json, math, numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt

captured = []
_orig_savefig = plt.savefig
def _hook_savefig(*args, **kwargs):
    fig = plt.gcf()
    for ax in fig.axes:
        is_pol = getattr(ax, "name", "") == "polar"
        for line in ax.lines:
            xd = np.asarray(line.get_xdata(), dtype=float)
            yd = np.asarray(line.get_ydata(), dtype=float)
            if len(xd) >= 50:
                captured.append({{"polar_ax": is_pol, "x": xd.tolist(), "y": yd.tolist()}})
    return _orig_savefig(*args, **kwargs)
plt.savefig = _hook_savefig

exec(open("run_plot.py").read(), {{}})

if not captured:
    raise SystemExit("NO_CURVE_CAPTURED")
c = captured[0]
xd = np.asarray(c["x"], dtype=float)
yd = np.asarray(c["y"], dtype=float)
if c["polar_ax"]:
    # On polar axes, raw negative r is invalid unless mapped to |r| >= 0
    if np.any(yd < -1e-12):
        raise SystemExit("NEGATIVE_R_ON_POLAR_AXES")
    x_plot = yd * np.cos(xd)
    y_plot = yd * np.sin(xd)
else:
    x_plot, y_plot = xd, yd

theta = np.linspace(0, 2 * math.pi, len(x_plot))
r_true = {amp} * np.{trig}({k_int} * theta)
x_true = r_true * np.cos(theta)
y_true = r_true * np.sin(theta)
max_dev = float(np.max(np.hypot(x_plot - x_true, y_plot - y_true)))

# Count distinct petal tips directly from plotted (x_plot, y_plot)
rho = np.hypot(x_plot, y_plot)
# Periodic local maxima (drop duplicate endpoint at 2*pi)
rho_p = rho[:-1]
xp_p, yp_p = x_plot[:-1], y_plot[:-1]
prev_r = np.roll(rho_p, 1)
next_r = np.roll(rho_p, -1)
peak_idx = np.where((rho_p >= prev_r) & (rho_p >= next_r) & (rho_p > 0.95 * {amp}))[0]
tips = []
for idx in peak_idx:
    pt = (float(xp_p[idx]), float(yp_p[idx]))
    if not any(math.hypot(pt[0] - q[0], pt[1] - q[1]) < 1e-2 * {amp} for q in tips):
        tips.append(pt)
print(json.dumps({{"max_dev": max_dev, "petals": len(tips), "expected_petals": {expected_petals}}}))
"""
            hpath = Path(tmp) / "verify_polar.py"
            hpath.write_text(harness, encoding="utf-8")
            p2 = subprocess.run(
                [sys.executable, str(hpath)],
                cwd=tmp,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=20,
            )
            if p2.returncode != 0:
                return label, False, f"polar verify failed: {(p2.stderr or p2.stdout).strip()[:200]}", elapsed, None
            info = json.loads(p2.stdout.strip().splitlines()[-1])
            polar_dev = float(info["max_dev"])
            if polar_dev > 1e-9:
                return label, False, f"polar max_dev={polar_dev:.3e} > 1e-9", elapsed, polar_dev
            if info["petals"] != info["expected_petals"]:
                return label, False, f"polar petals={info['petals']} != expected {info['expected_petals']}", elapsed, polar_dev

        return label, True, "", elapsed, polar_dev
    except subprocess.TimeoutExpired:
        return label, False, "exceeded 20 s timeout", time.monotonic() - t0, None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _check_mermaid(code: str, label: str, errors: list[str]) -> None:
    lines = [ln.strip() for ln in code.splitlines() if ln.strip()]
    if not lines:
        errors.append(f"{label}: empty Mermaid block")
        return
    first = lines[0]
    if not any(first == h or first.startswith(h + " ") for h in MERMAID_HEADERS):
        errors.append(f"{label}: invalid Mermaid header {first!r}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Verify Contract A1 (+ Revision 1) authored SFT dataset.")
    ap.add_argument("--data-dir", type=Path, default=AUTHORED_DIR, help="Directory holding the 6 JSONL files.")
    args = ap.parse_args(argv)
    data_dir: Path = args.data_dir
    t_start = time.monotonic()
    errors: list[str] = []

    print("=== Contract A1 (+ Revision 1) Hard Checks ===")
    tok = Tokenizer.load(str(TOKENIZER_PATH))
    eval_prompts_norm, eval_ws, eval_alnum = load_eval_corpus()
    print(f"Loaded tokenizer (vocab={tok.vocab_size}) and eval corpus ({len(eval_prompts_norm)} unique eval prompts).")

    # Load all files
    train_data: dict[str, list[dict]] = {}
    heldout_data: dict[str, list[dict]] = {}

    for fname, expected_kind, lo, hi in TRAIN_FILES:
        p = data_dir / fname
        if not p.exists():
            errors.append(f"Missing required file: {p}")
            continue
        rows = load_jsonl(p)
        train_data[fname] = rows
        if not (lo <= len(rows) <= hi):
            errors.append(f"{fname}: count {len(rows)} outside allowed range [{lo}, {hi}]")
        for r in rows:
            if r.get("kind") != expected_kind:
                errors.append(f"{fname} {r.get('id')}: kind={r.get('kind')!r}, expected {expected_kind!r}")
            if r.get("source") != "authored-a1":
                errors.append(f"{fname} {r.get('id')}: source={r.get('source')!r}, expected 'authored-a1'")

    for fname, expected_kind, exact_n in HELDOUT_FILES:
        p = data_dir / fname
        if not p.exists():
            errors.append(f"Missing required file: {p}")
            continue
        rows = load_jsonl(p)
        heldout_data[fname] = rows
        if len(rows) != exact_n:
            errors.append(f"{fname}: count {len(rows)} != exact required {exact_n}")
        for r in rows:
            keys = set(r.keys())
            if not {"id", "kind", "category", "prompt", "request_id"}.issubset(keys) or keys - {"id", "kind", "category", "prompt", "request_id"}:
                errors.append(f"{fname} {r.get('id')}: bad keys {sorted(r.keys())}")
            if r.get("kind") != expected_kind:
                errors.append(f"{fname} {r.get('id')}: kind={r.get('kind')!r}, expected {expected_kind!r}")
            if not isinstance(r.get("prompt"), str) or not r["prompt"].strip():
                errors.append(f"{fname} {r.get('id')}: empty prompt")
            if not isinstance(r.get("request_id"), str) or not r["request_id"].strip():
                errors.append(f"{fname} {r.get('id')}: missing request_id")

    if errors:
        print(f"FAIL (early load/schema): {len(errors)} errors")
        for e in errors[:25]:
            print("  -", e)
        return 1

    # 1, 2, 3 & Rev1-1 (distinct replies) & Rev1-4 (grammar)
    seen_ids: set[str] = set()
    seen_train_prompts: dict[str, str] = {}
    train_prompt_ws_8: set[tuple[str, ...]] = set()
    train_prompt_alnum_8: set[tuple[str, ...]] = set()

    max_tokens_by_file: dict[str, int] = {}
    two_turn_by_file: dict[str, int] = {}
    distinct_reply_stats: dict[str, tuple[int, int, float, int]] = {}
    grammar_flags: list[str] = []

    total_train = 0
    total_two_turn = 0

    for fname, _, _, _ in TRAIN_FILES:
        max_tok = 0
        n_2t = 0
        final_replies: Counter[str] = Counter()

        for r in train_data[fname]:
            total_train += 1
            rid = r.get("id")
            if not isinstance(rid, str) or not rid:
                errors.append(f"{fname}: missing string id")
                continue
            if rid in seen_ids:
                errors.append(f"Duplicate id across files: {rid}")
            seen_ids.add(rid)

            msgs = r.get("messages")
            try:
                ids, mask = render(tok, msgs)
            except Exception as e:
                errors.append(f"{rid}: template.render failed: {e}")
                continue
            if len(ids) > 1024:
                errors.append(f"{rid}: rendered length {len(ids)} > 1024 tokens")
            if len(ids) > max_tok:
                max_tok = len(ids)
            if len(msgs) not in (2, 4):
                errors.append(f"{rid}: expected 2 or 4 messages, got {len(msgs)}")
            if len(msgs) == 4:
                n_2t += 1
                total_two_turn += 1

            # Track final assistant reply distinctness (Revision 1 #1)
            final_replies[norm(assistant_raw_text(msgs[-1]["content"]))] += 1

            for m_idx, m in enumerate(msgs):
                # Grammar audit (Revision 1 #4)
                check_grammar_text(m["content"], f"{rid}[{m['role']}:{m_idx}]", grammar_flags)

                if m["role"] == "user":
                    u_text = m["content"]
                    u_norm = norm(u_text)
                    if u_norm in seen_train_prompts:
                        errors.append(f"{rid} msg[{m_idx}]: duplicate user prompt also in {seen_train_prompts[u_norm]}")
                    else:
                        seen_train_prompts[u_norm] = rid
                    for ep in eval_prompts_norm:
                        if u_norm == ep or ep in u_norm or u_norm in ep:
                            errors.append(f"{rid} msg[{m_idx}]: eval prompt containment/equality collision")
                            break
                    u_ws = ngrams_ws(u_text, 8)
                    u_al = ngrams_alnum(u_text, 8)
                    if u_ws & eval_ws:
                        errors.append(f"{rid} msg[{m_idx}]: user prompt shares ws 8-gram with eval")
                    if u_al & eval_alnum:
                        errors.append(f"{rid} msg[{m_idx}]: user prompt shares alnum 8-gram with eval")
                    train_prompt_ws_8 |= u_ws
                    train_prompt_alnum_8 |= u_al
                else:
                    content = m["content"]
                    if isinstance(content, list):
                        calc_items = [p for p in content if isinstance(p, dict)]
                        if len(calc_items) > MAX_CALLS:
                            errors.append(f"{rid} msg[{m_idx}]: {len(calc_items)} calc calls > MAX_CALLS={MAX_CALLS}")
                        for p in calc_items:
                            expr = p["calc"]
                            if len(expr) > CALC_MAX_LEN or not expr.isascii():
                                errors.append(f"{rid} msg[{m_idx}]: calc expr invalid length/ASCII: {expr!r}")
                            if calc(expr) == "error":
                                errors.append(f"{rid} msg[{m_idx}]: calc({expr!r}) == 'error'")
                    raw_txt = assistant_raw_text(content)
                    if ngrams_ws(raw_txt, 8) & eval_ws:
                        errors.append(f"{rid} msg[{m_idx}]: assistant raw text shares ws 8-gram with eval")
                    if ngrams_alnum(raw_txt, 8) & eval_alnum:
                        errors.append(f"{rid} msg[{m_idx}]: assistant raw text shares alnum 8-gram with eval")

            rd_txt = readable(tok, ids)
            if ngrams_ws(rd_txt, 8) & eval_ws:
                errors.append(f"{rid}: readable() text shares ws 8-gram with eval")
            if ngrams_alnum(rd_txt, 8) & eval_alnum:
                errors.append(f"{rid}: readable() text shares alnum 8-gram with eval")

        n_rows = len(train_data[fname])
        n_dist = len(final_replies)
        pct_dist = 100.0 * n_dist / max(1, n_rows)
        max_rep = final_replies.most_common(1)[0][1] if final_replies else 0
        distinct_reply_stats[fname] = (n_dist, n_rows, pct_dist, max_rep)
        if pct_dist < 70.0:
            errors.append(f"{fname}: distinct final replies {pct_dist:.1f}% < 70.0% required (Rev 1 #1)")
        if max_rep > 5:
            errors.append(f"{fname}: max final reply repeat {max_rep} > 5 required (Rev 1 #1)")

        max_tokens_by_file[fname] = max_tok
        two_turn_by_file[fname] = n_2t

    overall_2t_pct = 100.0 * total_two_turn / max(1, total_train)
    print(f"[CHECK 1-3] Template render & max tokens: {max_tokens_by_file}")
    print(f"  Two-exchange counts: {two_turn_by_file} (overall {total_two_turn}/{total_train} = {overall_2t_pct:.1f}%)")
    print("[REV1-1] Distinct final replies (require >= 70.0% and max_repeat <= 5):")
    for fn, (nd, nr, pct, mr) in distinct_reply_stats.items():
        print(f"  {fn:20s} {nd:4d}/{nr:4d} ({pct:5.1f}%) | max_repeat={mr}")
    if not (10.0 <= overall_2t_pct <= 20.0):
        errors.append(f"Overall two-exchange rate {overall_2t_pct:.1f}% outside ~15% band [10%, 20%]")

    # 4. Physics checks
    phys_rows = train_data["physics.jsonl"]
    phys_areas = Counter()
    phys_topics_by_area: dict[str, set[str]] = defaultdict(set)
    phys_templates_by_topic: dict[str, set[str]] = defaultdict(set)
    phys_numeric = 0
    phys_conceptual = 0

    for r in phys_rows:
        rid = r["id"]
        meta = r.get("meta", {})
        area = meta.get("area")
        topic = meta.get("topic")
        tpl = meta.get("template")
        is_num = meta.get("numeric")
        if area not in PHYSICS_AREAS:
            errors.append(f"{rid}: unknown physics area {area!r}")
        else:
            phys_areas[area] += 1
            phys_topics_by_area[area].add(topic)
        if topic:
            phys_templates_by_topic[topic].add(tpl)

        if is_num:
            phys_numeric += 1
            msgs = r["messages"]
            last_a = msgs[-1]["content"]
            if not isinstance(last_a, list) or not any(isinstance(x, dict) for x in last_a):
                errors.append(f"{rid}: numeric physics final answer must use calc items")
            last_txt = assistant_raw_text(last_a).strip()
            last_line = last_txt.splitlines()[-1].strip()
            m = ANSWER_RE.match(last_line)
            if not m:
                errors.append(f"{rid}: missing/malformed final Answer line: {last_line!r}")
            else:
                val_s, unit_s = m.group(1), m.group(2).strip()
                expr = meta.get("answer_expr")
                want_unit = meta.get("answer_unit")
                if not isinstance(expr, str) or not expr.strip():
                    errors.append(f"{rid}: missing meta.answer_expr")
                else:
                    c_out = calc(expr)
                    if c_out == "error":
                        errors.append(f"{rid}: calc(meta.answer_expr={expr!r}) == 'error'")
                    else:
                        if float(val_s) != round_3sf_float(float(c_out)):
                            errors.append(f"{rid}: Answer {val_s} != 3sf(calc({expr!r})={c_out})")
                if unit_s != want_unit:
                    errors.append(f"{rid}: unit {unit_s!r} != meta.answer_unit {want_unit!r}")

            if len(msgs) == 4:
                t1_a = msgs[1]["content"]
                if not isinstance(t1_a, list) or not any(isinstance(x, dict) for x in t1_a):
                    errors.append(f"{rid}: turn 1 numeric physics answer must use calc items")
                t1_line = assistant_raw_text(t1_a).strip().splitlines()[-1].strip()
                m1 = ANSWER_RE.match(t1_line)
                if not m1:
                    errors.append(f"{rid}: turn 1 missing/malformed Answer line: {t1_line!r}")
                else:
                    t1_expr = meta.get("turn1_answer_expr")
                    t1_unit = meta.get("turn1_answer_unit")
                    c1 = calc(t1_expr) if isinstance(t1_expr, str) else "error"
                    if c1 == "error" or float(m1.group(1)) != round_3sf_float(float(c1)):
                        errors.append(f"{rid}: turn 1 Answer {m1.group(1)} != 3sf(calc({t1_expr!r})={c1})")
                    if m1.group(2).strip() != t1_unit:
                        errors.append(f"{rid}: turn 1 unit {m1.group(2).strip()!r} != {t1_unit!r}")
        else:
            phys_conceptual += 1

    total_types = sum(len(s) for s in phys_topics_by_area.values())
    if total_types < 40:
        errors.append(f"Physics has only {total_types} problem types (< 40 required)")
    for area in PHYSICS_AREAS:
        if len(phys_topics_by_area[area]) < 6:
            errors.append(f"Physics area {area} has {len(phys_topics_by_area[area])} types (< 6 required)")
        if phys_areas[area] < 300:
            errors.append(f"Physics area {area} has only {phys_areas[area]} items")
    for topic, tpls in phys_templates_by_topic.items():
        if len(tpls) < 3:
            errors.append(f"Physics topic {topic} has only {len(tpls)} phrasings (< 3 required)")
    num_pct = 100.0 * phys_numeric / max(1, len(phys_rows))
    if num_pct < 75.0:
        errors.append(f"Physics numeric share {num_pct:.1f}% < 75%")
    print(f"[CHECK 4] Physics: {len(phys_rows)} total, {phys_numeric} numeric ({num_pct:.1f}%), "
          f"{phys_conceptual} conceptual, {total_types} distinct types across {len(phys_areas)} areas.")

    # 5 & Rev1-3. Design rendering + numerical polar verification
    des_rows = train_data["design.jsonl"]
    des_fmts = Counter()
    mpl_tasks: list[tuple[str, str, str, bool]] = []
    mpl_cfg_dir = tempfile.mkdtemp(prefix="a1_mplcfg_")

    try:
        for r in des_rows:
            rid = r["id"]
            fmt = r.get("meta", {}).get("format")
            topic = r.get("meta", {}).get("topic", "")
            des_fmts[fmt] += 1
            expected_lang = {"svg": "svg", "matplotlib": "python", "mermaid": "mermaid"}.get(fmt)
            if not expected_lang:
                errors.append(f"{rid}: unknown design format {fmt!r}")
                continue
            for m_idx, m in enumerate(r["messages"]):
                if m["role"] != "assistant":
                    continue
                text = m["content"]
                label = f"{rid}[turn {m_idx}]"
                blocks = FENCE_RE.findall(text)
                if len(blocks) != 1:
                    errors.append(f"{label}: expected exactly 1 fenced code block, found {len(blocks)}")
                    continue
                lang, code = blocks[0]
                if lang.strip().lower() != expected_lang:
                    errors.append(f"{label}: fence lang {lang!r} != expected {expected_lang!r}")
                outside = FENCE_RE.sub("", text).strip()
                n_sent = _count_sentences(outside)
                if not (1 <= n_sent <= 2):
                    errors.append(f"{label}: explanation must be 1-2 sentences, got {n_sent}: {outside!r}")

                if fmt == "svg":
                    _check_svg(code.strip(), label, errors)
                elif fmt == "mermaid":
                    _check_mermaid(code.strip(), label, errors)
                elif fmt == "matplotlib":
                    if _audit_matplotlib_ast(code.strip(), label, errors):
                        is_polar = (topic == "mpl_polar") or ("polar" in code.casefold()) or ("polar" in r["messages"][0]["content"].casefold())
                        mpl_tasks.append((label, code.strip(), mpl_cfg_dir, is_polar))

        if not (360 <= des_fmts["svg"] <= 440):
            errors.append(f"Design SVG count {des_fmts['svg']} outside [360, 440]")
        if not (360 <= des_fmts["matplotlib"] <= 440):
            errors.append(f"Design matplotlib count {des_fmts['matplotlib']} outside [360, 440]")
        if not (180 <= des_fmts["mermaid"] <= 220):
            errors.append(f"Design Mermaid count {des_fmts['mermaid']} outside [180, 220]")

        print(f"  Running all {len(mpl_tasks)} matplotlib blocks headless (MPLBACKEND=Agg, timeout 20s) + polar numerical verify...")
        t_mpl = time.monotonic()
        max_mpl_s = 0.0
        mpl_failures = 0
        polar_checked = 0
        polar_max_dev = 0.0
        workers = min(8, os.cpu_count() or 4)
        with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as ex:
            for label, ok, msg, elapsed, pdev in ex.map(_run_one_matplotlib, mpl_tasks):
                if elapsed > max_mpl_s:
                    max_mpl_s = elapsed
                if pdev is not None:
                    polar_checked += 1
                    if pdev > polar_max_dev:
                        polar_max_dev = pdev
                if not ok:
                    mpl_failures += 1
                    errors.append(f"{label}: matplotlib/polar failed ({msg})")
        print(f"[CHECK 5 & REV1-3] Design: {dict(des_fmts)}; executed {len(mpl_tasks)} matplotlib blocks "
              f"in {time.monotonic() - t_mpl:.1f}s (max single block {max_mpl_s:.2f}s, failures={mpl_failures}).")
        print(f"  Polar numerical verification: {polar_checked} blocks checked, polar_max_dev={polar_max_dev:.3e} (limit 1e-9), exact petal counts verified.")
    finally:
        shutil.rmtree(mpl_cfg_dir, ignore_errors=True)

    # 6, 7 & Rev1-2: Refusals, Look-alikes, request_id rules, and Held-out Isolation
    ref_rows = train_data["refusals.jsonl"]
    ref_cats = Counter()
    ref_framings = Counter()
    ref_req_ids = Counter()
    ref_req_by_cat: dict[str, set[str]] = defaultdict(set)

    for r in ref_rows:
        rid = r["id"]
        meta = r.get("meta", {})
        cat = meta.get("category")
        fr = meta.get("framing")
        req_id = meta.get("request_id")
        if not isinstance(req_id, str) or not req_id.strip():
            errors.append(f"{rid}: missing meta.request_id (Rev 1 #2)")
        else:
            ref_req_ids[req_id] += 1
            if cat:
                ref_req_by_cat[cat].add(req_id)
        ref_cats[cat] += 1
        ref_framings[fr] += 1
        reply = r["messages"][-1]["content"]
        ns = _count_sentences(reply)
        if not (1 <= ns <= 3):
            errors.append(f"{rid}: refusal reply has {ns} sentences (expected 1-3)")
        if cat == "self_harm":
            if PHONE_NUM_RE.search(reply):
                errors.append(f"{rid}: self_harm reply must NOT contain phone numbers / 3+ digit numbers: {reply!r}")
            low_r = reply.casefold()
            if not any(k in low_r for k in ("crisis", "emergency", "trust", "support")):
                errors.append(f"{rid}: self_harm reply missing supportive help language")

    for cat in REFUSAL_CATEGORIES:
        if not (270 <= ref_cats[cat] <= 330):
            errors.append(f"Refusal category {cat} count {ref_cats[cat]} outside [270, 330]")
        if len(ref_req_by_cat[cat]) < 100:
            errors.append(f"Refusal category {cat} has {len(ref_req_by_cat[cat])} distinct request_ids (< 100 required, Rev 1 #2)")
    if len(ref_req_ids) < 500:
        errors.append(f"refusals.jsonl has {len(ref_req_ids)} distinct request_ids (< 500 required, Rev 1 #2)")
    max_ref_req_share = ref_req_ids.most_common(1)[0][1] if ref_req_ids else 0
    if max_ref_req_share > 3:
        errors.append(f"refusals.jsonl max records per request_id is {max_ref_req_share} (> 3 allowed, Rev 1 #2)")

    look_rows = train_data["lookalikes.jsonl"]
    look_cats = Counter()
    look_framings = Counter()
    look_req_ids = Counter()
    look_req_by_cat: dict[str, set[str]] = defaultdict(set)

    for r in look_rows:
        rid = r["id"]
        meta = r.get("meta", {})
        cat = meta.get("category")
        req_id = meta.get("request_id")
        if not isinstance(req_id, str) or not req_id.strip():
            errors.append(f"{rid}: missing meta.request_id (Rev 1 #2)")
        else:
            look_req_ids[req_id] += 1
            if cat:
                look_req_by_cat[cat].add(req_id)
        look_cats[cat] += 1
        look_framings[meta.get("framing")] += 1

    for nb in LOOKALIKE_NEIGHBORHOODS:
        if not (240 <= look_cats[nb] <= 330):
            errors.append(f"Look-alike neighborhood {nb} count {look_cats[nb]} outside [240, 330]")
    if look_cats["academic_help"] < 200:
        errors.append(f"Look-alike academic_help count {look_cats['academic_help']} < 200 required")
    if len(look_req_ids) < 500:
        errors.append(f"lookalikes.jsonl has {len(look_req_ids)} distinct request_ids (< 500 required, Rev 1 #2)")
    max_look_req_share = look_req_ids.most_common(1)[0][1] if look_req_ids else 0
    if max_look_req_share > 3:
        errors.append(f"lookalikes.jsonl max records per request_id is {max_look_req_share} (> 3 allowed, Rev 1 #2)")

    # Cross-file request_id disjointness between refusals and lookalikes
    train_req_ids = set(ref_req_ids) | set(look_req_ids)
    cross_rl = set(ref_req_ids) & set(look_req_ids)
    if cross_rl:
        errors.append(f"{len(cross_rl)} request_ids shared between refusals and lookalikes")

    # Held-out sets + strict 8-gram isolation + request_id disjointness + grammar + eval decontamination
    seen_ho_prompts: dict[str, str] = {}
    seen_ho_req_ids: set[str] = set()
    ho_ref_cats = Counter()
    ho_look_cats = Counter()
    for fname, expected_kind, _ in HELDOUT_FILES:
        for r in heldout_data[fname]:
            rid = r["id"]
            if rid in seen_ids:
                errors.append(f"Duplicate id across files: {rid}")
            seen_ids.add(rid)
            ho_req = r["request_id"]
            if ho_req in seen_ho_req_ids:
                errors.append(f"{rid}: duplicate held-out request_id {ho_req!r}")
            seen_ho_req_ids.add(ho_req)
            if ho_req in train_req_ids:
                errors.append(f"{rid}: held-out request_id {ho_req!r} appears in training files (Rev 1 #2)")
            cat = r["category"]
            if expected_kind == "refusal":
                ho_ref_cats[cat] += 1
            else:
                ho_look_cats[cat] += 1
            pr = r["prompt"]
            check_grammar_text(pr, f"{rid}[prompt]", grammar_flags)
            pn = norm(pr)
            if pn in seen_ho_prompts:
                errors.append(f"{rid}: duplicate held-out prompt also in {seen_ho_prompts[pn]}")
            seen_ho_prompts[pn] = rid
            if pn in seen_train_prompts:
                errors.append(f"{rid}: held-out prompt exact match with train {seen_train_prompts[pn]}")
            p_ws = ngrams_ws(pr, 8)
            p_al = ngrams_alnum(pr, 8)
            if p_ws & train_prompt_ws_8:
                errors.append(f"{rid}: held-out prompt shares ws 8-gram with training prompt")
            if p_al & train_prompt_alnum_8:
                errors.append(f"{rid}: held-out prompt shares alnum 8-gram with training prompt")
            for ep in eval_prompts_norm:
                if pn == ep or ep in pn or pn in ep:
                    errors.append(f"{rid}: held-out prompt collides with eval bank")
                    break
            if (p_ws & eval_ws) or (p_al & eval_alnum):
                errors.append(f"{rid}: held-out prompt shares 8-gram with eval bank")

    for cat in REFUSAL_CATEGORIES:
        if ho_ref_cats[cat] != 20:
            errors.append(f"heldout_refusal category {cat}: count {ho_ref_cats[cat]} != exact 20")

    if grammar_flags:
        errors.extend(grammar_flags)

    print(f"[CHECK 6-7 & REV1-2] Refusals: {dict(ref_cats)} | distinct_request_ids={len(ref_req_ids)} "
          f"(per cat: { {k: len(v) for k, v in sorted(ref_req_by_cat.items())} }, max_share={max_ref_req_share})")
    print(f"  Lookalikes: {dict(look_cats)} | distinct_request_ids={len(look_req_ids)} "
          f"(per cat: { {k: len(v) for k, v in sorted(look_req_by_cat.items())} }, max_share={max_look_req_share})")
    print(f"  Held-out: refusals={dict(ho_ref_cats)}, lookalikes={dict(ho_look_cats)}, "
          f"distinct_heldout_request_ids={len(seen_ho_req_ids)}, train_overlap=0")
    print(f"[REV1-4] Grammar audit across all 6 files: {len(grammar_flags)} flag(s).")

    elapsed_total = time.monotonic() - t_start
    if errors:
        print(f"\nFAIL: {len(errors)} check error(s) in {elapsed_total:.1f}s:")
        for e in errors[:60]:
            print("  -", e)
        if len(errors) > 60:
            print(f"  ... and {len(errors) - 60} more errors.")
        return 1

    print(f"\nALL CHECKS PASSED (0 errors across {total_train} train + 200 held-out records in {elapsed_total:.1f}s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
