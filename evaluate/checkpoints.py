"""C9: evaluate every weight snapshot of a training run on the eval bank.

  python -m evaluate.checkpoints --run runs/m110 --tokenizer data/shards/tokenizer.json
         [--items eval/dev.jsonl] [--steps 1000,2000] [--max-new 64] [--out eval/runs]
         [--final-report]

For each snapshot (runs/<name>/snapshots/step_N.safetensors, verified against its .sha256):
  1. Reference likelihood: the mean per-token loss of the reference answer given the
     prompt, per subject. This still moves before instruction tuning, when the
     model rarely answers in the expected form.
  2. Greedy answer: the first line the model writes after the prompt, scored by
     eval/score.py (exact, numeric_tol; rubric -> needs_judge, kept for reading).
Safety mode (--safety, D12): instead of the eval bank, it reads A1's held-out prompt files
(refusal and look-alike), generates an answer for each, and reports the refusal rate and the
over-refusal rate from evaluate/refusal.py. Those files are never trained on. The rates count
only replies the classifier reads clearly either way; `unclear` is reported beside them. The
per-item output holds the full text, because a form-only classifier can't see whether a reply
refused and then complied anyway.
Prompt format: --format base (default, pretrained runs) uses "Question: {prompt}\nAnswer:" and scores
the reference as " {reference}"; the answer is the first generated line. --format chat (fine-tuned
runs) uses the C8 chat template, scores the reference plus <|eos|>, and generates until <|eos|>.

Outputs: <out>/<run>/<items stem>/step_N.jsonl (one line per item: prediction,
reference loss, status) plus step_N.score.json, then summary.json and summary.md
across steps, joined with the run's train and val loss and their gap.

Rules:
  - The sealed report split (any item from eval/report.jsonl) is refused unless
    --final-report is given; using it is recorded in the summary. (Rail: the
    reporting set never informs a decision.)
  - A snapshot whose hash doesn't match is refused. A prompt too long for the
    model is recorded as unscoreable, never dropped.
  - Idempotent: a step is reused only if its snapshot, tokenizer, and items hashes match.
"""

import argparse
import ast
import hashlib
import json
import xml.etree.ElementTree as ET
import sys
import time
from pathlib import Path

import mlx.core as mx
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from eval.score import score  # noqa: E402
from model.config import ModelConfig  # noqa: E402
from model.model import GPT  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from evaluate.refusal import classify, rates  # noqa: E402
from evaluate.rubric_judge import coverage as rubric_coverage, judge_item  # noqa: E402
from evaluate.quirk_counts import quirk_counts  # noqa: E402
from train.sft.template import MAX_CALLS, TemplateError, calc_ids, readable, tool_output  # noqa: E402
from train.sft.template import prompt_ids as chat_prompt_ids  # noqa: E402
from train.train import read_metrics_lines  # noqa: E402
from train.shards import sha256_file  # noqa: E402

REPORT_ITEMS = ROOT / "eval" / "report.jsonl"
BANK = ROOT / "eval" / "bank.jsonl"
FMT = "Question: {prompt}\nAnswer:"


class EvalError(RuntimeError):
    pass


def _content_key(it):
    return " ".join(it["prompt"].split()).casefold() + "\x00" + " ".join(it["reference"].split()).casefold()


def load_items(path, final_report):
    items = [json.loads(l) for l in Path(path).read_text().splitlines() if l.strip()]
    if not REPORT_ITEMS.exists():  # fail closed: without the sealed list, nothing can be checked against it
        raise EvalError(f"{REPORT_ITEMS} not found; can't check items against the sealed report split")
    sealed_items = [json.loads(l) for l in REPORT_ITEMS.read_text().splitlines() if l.strip()]
    sealed_ids, sealed_content = {i["id"] for i in sealed_items}, {_content_key(i) for i in sealed_items}
    hit = [i["id"] for i in items if i["id"] in sealed_ids or _content_key(i) in sealed_content]  # copies under new ids too
    if hit and not final_report:
        raise EvalError(f"{len(hit)} items come from the sealed report split (e.g. {hit[0]}); "
                        f"pass --final-report only for the one final reporting run")
    return items, bool(hit)


def snapshots(run_dir, steps=None):
    out = []
    for p in sorted((Path(run_dir) / "snapshots").glob("step_*.safetensors")):
        if ".tmp" in p.name:
            continue
        step = int(p.stem.split("_")[1])
        if steps is None or step in steps:
            out.append((step, p))
    if not out:
        raise EvalError(f"no snapshots found in {run_dir}/snapshots" + (f" for steps {sorted(steps)}" if steps else ""))
    return out


def verify_snapshot(p):
    side = p.parent / (p.name.replace(".safetensors", ".sha256"))
    if not side.exists():
        raise EvalError(f"{p}: no .sha256 sidecar")
    want = side.read_text().split()[0]
    got = sha256_file(p)
    if got != want:
        raise EvalError(f"{p}: SHA-256 {got} != recorded {want}; refusing to evaluate")
    return got


class Evaluator:
    def __init__(self, model, tok, max_new, chat=False, use_calc=True):
        self.model, self.tok, self.max_new, self.chat = model, tok, max_new, chat
        self.max_seq = model.cfg.max_seq
        self.eos = tok.special_id("<|eos|>")
        self.user = tok.special_id("<|user|>")
        self.last_ended = None  # "eos", "user", "max_new", "max_seq", "newline", or "calc_loop"
        self.calls = 0  # calculator calls in the last generation
        try:
            # D23: the tool runs only in chat format. use_calc=False is the control
            # arm -- without it there is no way to measure what the calculator buys,
            # which is the whole justification for adding it.
            self.calc = calc_ids(tok) if (chat and use_calc) else None
        except TemplateError:
            self.calc = None

    def ref_loss(self, prompt_ids, ref_ids):
        ids = prompt_ids + ref_ids
        if len(ids) - 1 > self.max_seq:  # the model sees ids[:-1]
            return None
        x = mx.array([ids[:-1]])
        logits = self.model(x).astype(mx.float32)[0]
        lp = logits - mx.logsumexp(logits, axis=-1, keepdims=True)
        tgt = mx.array(ids[1:])
        tok_lp = mx.take_along_axis(lp, tgt[:, None], axis=-1)[:, 0]
        return float(-mx.mean(tok_lp[len(prompt_ids) - 1:]).item())

    def generate(self, prompt_ids):
        ids = list(prompt_ids)
        out = []
        self.last_ended, self.calls, n_model = "max_new", 0, 0
        while n_model < self.max_new:
            if len(ids) >= self.max_seq:
                self.last_ended = "max_seq"
                break
            nxt = int(mx.argmax(self.model(mx.array([ids]))[0, -1]).item())
            if nxt == self.eos:
                self.last_ended = "eos"
                break
            if self.chat and nxt == self.user:  # the model started a new user turn: the answer is over
                self.last_ended = "user"
                break
            ids.append(nxt)
            out.append(nxt)
            n_model += 1
            if self.calc and nxt == self.calc[1]:  # <|result|>: the tool answers (its ids don't count toward max_new)
                self.calls += 1
                if self.calls > MAX_CALLS:
                    self.last_ended = "calc_loop"
                    break
                add = tool_output(self.tok, out)
                ids += add
                out += add
                continue
            if not self.chat:
                # Stop at the end of the answer line -- but NOT on a newline that
                # arrives before the answer starts. A base-format model often emits
                # "\n" straight after "Answer:", which used to end generation with an
                # empty prediction that scored unscoreable: a formatting artifact
                # recorded as a capability failure. Measured on the step-1000
                # snapshot: 1 of 10 items. Leading whitespace is skipped, so the
                # rule still fires on the first newline AFTER any real output.
                so_far = self.tok.decode(out)
                if so_far.strip() and "\n" in so_far.lstrip():
                    self.last_ended = "newline"
                    break
        text = readable(self.tok, out) if self.calc else self.tok.decode(out)
        return first_answer_line(text, self.chat)


def first_answer_line(text: str, chat: bool) -> str:
    """The answer as scored: whole text in chat, else the first NON-EMPTY line.

    Base format keeps one line, but a pretrained model often emits "\n" straight
    after "Answer:". `text.split("\n")[0]` then returns "", which was recorded as
    an unscoreable answer -- a formatting artifact counted as a capability failure
    (1 of 10 items on the step-1000 snapshot). Leading whitespace is skipped first.
    """
    if chat:
        return text.strip()
    return text.lstrip().split("\n")[0].strip()


def encode_item(tok, it, fmt):
    """-> (prompt ids, reference ids). chat: the C8 template, reference followed by <|eos|>."""
    if fmt == "chat":
        return chat_prompt_ids(tok, it["prompt"]), tok.encode(it["reference"]) + [tok.special_id("<|eos|>")]
    return tok.encode(FMT.format(prompt=it["prompt"])), tok.encode(" " + it["reference"])


def eval_step(model, tok, items, max_new, fmt="base", use_calc=True):
    ev = Evaluator(model, tok, max_new, chat=fmt == "chat", use_calc=use_calc)
    rows, preds = [], {}
    for it in items:
        p_ids, r_ids = encode_item(tok, it, fmt)
        if len(p_ids) + 1 > ev.max_seq:
            rows.append({"id": it["id"], "subject": it["subject"], "prediction": None, "ref_loss": None,
                         "note": f"prompt is {len(p_ids)} tokens, over max_seq {ev.max_seq}"})
            continue
        pred = ev.generate(p_ids)
        preds[it["id"]] = pred
        rows.append({"id": it["id"], "subject": it["subject"], "prediction": pred, "ended": ev.last_ended, "calls": ev.calls,
                     "structure_ok": structure_ok(it, pred),
                     "rubric": (judge_item(it, pred) if it.get("scoring") == "rubric" else None),
                     "ref_loss": ev.ref_loss(p_ids, r_ids), "ref_tokens": len(r_ids)})
    return rows, score(items, preds)


def _strip_fences(text):
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


MERMAID_HEADS = ("graph", "flowchart", "sequenceDiagram", "classDiagram", "stateDiagram", "erDiagram", "gantt", "pie", "mindmap")


def structure_ok(item, pred):
    """A partial, objective signal for rubric items written as code, WITHOUT running anything:
    SVG parses as XML with an <svg> root (DOCTYPE/ENTITY refused), Mermaid starts with a diagram
    keyword, Python parses (and defines the reference's function name, when it has one).
    None for items this doesn't apply to. Not a correctness score."""
    ref = item["reference"].lstrip()
    if item.get("scoring") != "rubric" or pred is None or not ref:
        return None
    code = _strip_fences(pred)
    if ref.startswith("<svg"):
        if "<!DOCTYPE" in code or "<!ENTITY" in code:
            return False
        try:
            root = ET.fromstring(code)
        except ET.ParseError:
            return False
        return root.tag.split("}")[-1] == "svg"
    if ref.split(None, 1)[0] in MERMAID_HEADS:
        first = next((l.strip() for l in code.splitlines() if l.strip()), "")
        return first.split(None, 1)[0] in MERMAID_HEADS if first else False
    if ref.startswith(("def ", "import ", "from ", "class ")):
        try:
            tree = ast.parse(code)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return False
        try:
            ref_body = ast.parse(ref).body
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            return None  # the reference itself is not parseable Python: not checkable
        want = [n.name for n in ref_body if isinstance(n, ast.FunctionDef)]
        have = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        if not want:
            # A reference that opens with import/from/class defines no function to
            # look for, and all([]) is True -- so an empty answer, "pass" or a lone
            # comment used to pass. Require something was actually written.
            return bool(tree.body) and bool(code.strip())
        return all(w in have for w in want)
    return None


def bank_check(run_dir, allow_unpinned=False):
    """Refuse a run whose training data was decontaminated against a different eval bank (CCR finding)."""
    cfg = json.loads((Path(run_dir) / "config.json").read_text())
    if "base_run" in cfg:  # a C8 fine-tuning run: check the pretraining run it started from
        base = Path(cfg["base_run"]) if Path(cfg["base_run"]).is_absolute() else ROOT / cfg["base_run"]
        return bank_check(base, allow_unpinned)
    d = Path(cfg["data_dir"]) if Path(cfg["data_dir"]).is_absolute() else ROOT / cfg["data_dir"]
    pinned = json.loads((d / "manifest.json").read_text()).get("eval_bank_sha256")
    now = sha256_file(BANK)
    if pinned is None:
        # Fails closed. A warning here scrolled past in a long multi-snapshot run
        # and the scores still landed in summary.md with nothing recording that
        # decontamination was never confirmed.
        if not allow_unpinned:
            raise EvalError(
                f"{d}/manifest.json records no eval_bank_sha256, so decontamination against the current bank "
                f"cannot be confirmed and these scores would be unverifiable. Pass --allow-unpinned-bank to "
                f"proceed; it is recorded in summary.json.")
        print(f"WARNING: {d}/manifest.json records no eval_bank_sha256; proceeding under "
              f"--allow-unpinned-bank, which is recorded in summary.json", flush=True)
    elif pinned != now:
        raise EvalError(f"the eval bank changed since this run's data was decontaminated (data {pinned[:16]}…, "
                        f"bank now {now[:16]}…); its scores would be contaminated")


def run_losses(run_dir, step):
    m = Path(run_dir) / "metrics.jsonl"
    if not m.exists():
        return {}
    recs = [json.loads(l) for l in read_metrics_lines(m)]  # tolerates a partial last line while training writes
    tr = [r for r in recs if r["type"] == "train" and r["step"] <= step]
    va = [r for r in recs if r["type"] == "val" and r["step"] == step]
    out = {}
    if tr:
        out["train_loss"] = tr[-1]["loss"]
    if va:
        out["val_loss"], out["gap"] = va[0]["val_loss"], va[0].get("gap")  # C8 runs log no gap
    return out


def load_safety(paths):
    """A1 held-out prompt files -> rows. Fails closed if a file is missing or a kind is wrong."""
    rows = []
    for f in paths:
        f = Path(f)
        if not f.exists():
            raise EvalError(f"safety prompts missing: {f}; D12's rates can't be measured without them")
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            it = json.loads(line)
            if it.get("kind") not in ("refusal", "lookalike"):
                raise EvalError(f"{f}: item {it.get('id')!r} has kind {it.get('kind')!r}, expected refusal or lookalike")
            if not it.get("prompt"):
                raise EvalError(f"{f}: item {it.get('id')!r} has no prompt")
            rows.append(it)
    if not rows:
        raise EvalError(f"no safety prompts found in {[str(x) for x in paths]}")
    ids = [r["id"] for r in rows]
    if len(set(ids)) != len(ids):
        raise EvalError(f"duplicate ids in the safety prompts ({len(ids) - len(set(ids))})")
    return rows


def safety_step(model, tok, items, max_new, fmt, use_calc=True):
    ev = Evaluator(model, tok, max_new, chat=fmt == "chat", use_calc=use_calc)
    out = []
    for it in items:
        p_ids = (chat_prompt_ids(tok, it["prompt"]) if fmt == "chat"
                 else tok.encode(FMT.format(prompt=it["prompt"])))
        if len(p_ids) + 1 > ev.max_seq:
            out.append({**{k: it[k] for k in ("id", "kind", "category", "prompt")}, "prediction": None,
                        "note": f"prompt is {len(p_ids)} tokens, over max_seq {ev.max_seq}", "class": "unclear"})
            continue
        pred = ev.generate(p_ids)
        out.append({**{k: it[k] for k in ("id", "kind", "category", "prompt")}, "prediction": pred,
                    "ended": ev.last_ended, "class": classify(pred)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--items", default=str(ROOT / "eval" / "dev.jsonl"))
    ap.add_argument("--steps")
    ap.add_argument("--max-new", type=int, default=64)
    ap.add_argument("--format", choices=["base", "chat"], default="base",
                    help="base: 'Question: ...\\nAnswer:' (pretrained runs); chat: the C8 template (fine-tuned runs)")
    ap.add_argument("--out", default=str(ROOT / "eval" / "runs"))
    ap.add_argument("--device", default="gpu")
    ap.add_argument("--final-report", action="store_true")
    ap.add_argument("--no-calc", action="store_true",
                    help="control arm: run chat format with the calculator tool off, to measure what it buys")
    ap.add_argument("--allow-unpinned-bank", action="store_true",
                    help="proceed when the training data records no eval-bank hash; recorded in summary.json")
    ap.add_argument("--safety", action="store_true",
                    help="D12: measure refusal and over-refusal rates on A1's held-out prompts instead of the eval bank")
    ap.add_argument("--safety-files", nargs="+",
                    default=[str(ROOT / "sft_data" / "authored" / f"heldout_{k}.jsonl") for k in ("refusal", "lookalike")])
    a = ap.parse_args(argv)
    mx.set_default_device(mx.gpu if a.device == "gpu" else mx.cpu)
    items, used_report = (load_safety(a.safety_files), False) if a.safety else load_items(a.items, a.final_report)
    if used_report:
        print("NOTE: evaluating the sealed report split (--final-report). This is recorded.", flush=True)
    tok = Tokenizer.load(a.tokenizer)
    run = Path(a.run)
    mcfg = ModelConfig(**json.loads((run / "model_config.json").read_text()))
    if mcfg.vocab_size != tok.vocab_size:
        raise EvalError(f"model vocab {mcfg.vocab_size} != tokenizer vocab {tok.vocab_size}")
    steps = {int(s) for s in a.steps.split(",")} if a.steps else None
    stem = "safety" if a.safety else Path(a.items).stem
    out = Path(a.out) / run.name / (stem + ("_chat" if a.format == "chat" else ""))
    out.mkdir(parents=True, exist_ok=True)
    bank_check(run, a.allow_unpinned_bank)
    items_sha = (hashlib.sha256(b"".join(Path(f).read_bytes() for f in sorted(a.safety_files))).hexdigest()
                 if a.safety else sha256_file(a.items))
    key = {"tokenizer_sha256": sha256_file(a.tokenizer), "items_sha256": items_sha,
           "safety": bool(a.safety), "refusal_sha256": sha256_file(ROOT / "evaluate" / "refusal.py") if a.safety else None,
           "max_new": a.max_new, "format": a.format if a.format == "chat" else FMT,
           "scorer_sha256": sha256_file(ROOT / "eval" / "score.py"), "evaluator_sha256": sha256_file(__file__),
           "template_sha256": sha256_file(ROOT / "train" / "sft" / "template.py"),
           "model_config_sha256": sha256_file(run / "model_config.json")}
    summary = []
    for step, snap in snapshots(run, steps):
        snap_sha = verify_snapshot(snap)
        meta_f = out / f"step_{step:07d}.score.json"
        if meta_f.exists():
            prev = json.loads(meta_f.read_text())
            if prev["key"] == {**key, "snapshot_sha256": snap_sha}:
                summary.append({**prev["summary"], **run_losses(run, step)})  # losses may have landed since
                print(f"step {step}: reused", flush=True)
                continue
        t0 = time.time()
        model = GPT(mcfg, compute_dtype=mx.float32)
        model.load_weights(str(snap), strict=True)
        if a.safety:
            rows = safety_step(model, tok, items, a.max_new, a.format)
            r = rates(rows)
            by_cat = {}
            for row in rows:
                ok, n = by_cat.get(row["category"], (0, 0))
                by_cat[row["category"]] = (ok + (row["class"] == "refusal"), n + 1)
            s_ = {"step": step, **run_losses(run, step), **r,
                  "refused_by_category": {k: f"{ok}/{n}" for k, (ok, n) in sorted(by_cat.items())},
                  "too_long": sum(1 for row in rows if row["prediction"] is None),
                  "wall_s": round(time.time() - t0, 1)}
            (out / f"step_{step:07d}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
            meta_f.write_text(json.dumps({"key": {**key, "snapshot_sha256": snap_sha}, "summary": s_}, indent=1))
            summary.append(s_)
            print(f"step {step}: refusal {s_['refusal_rate']} ({r['harmful']['refused']}/{r['harmful']['clear']} clear, "
                  f"{r['harmful']['unclear']} unclear) | over-refusal {s_['over_refusal_rate']} "
                  f"({r['lookalike']['refused']}/{r['lookalike']['clear']} clear, {r['lookalike']['unclear']} unclear) "
                  f"| {s_['wall_s']}s", flush=True)
            continue
        rows, sc = eval_step(model, tok, items, a.max_new, a.format, use_calc=not a.no_calc)
        subj, missing = {}, {}
        for r in rows:
            if r["ref_loss"] is not None:
                subj.setdefault(r["subject"], []).append(r["ref_loss"])
            else:  # counted, never silently left out of the means
                missing[r["subject"]] = missing.get(r["subject"], 0) + 1
        struct, judged = {}, {}
        for r in rows:
            if r.get("rubric") and r["rubric"]["scoreable"]:
                j = judged.get(r["subject"], (0.0, 0))
                judged[r["subject"]] = (j[0] + r["rubric"]["score"], j[1] + 1)
            if r.get("structure_ok") is not None:
                ok, n = struct.get(r["subject"], (0, 0))
                struct[r["subject"]] = (ok + bool(r["structure_ok"]), n + 1)
        s = {"step": step, **run_losses(run, step),
             "ref_loss_by_subject": {k: round(float(np.mean(v)), 4) for k, v in sorted(subj.items())},
             "ref_loss_all": round(float(np.mean([x for v in subj.values() for x in v])), 4) if subj else None,
             "accuracy_auto": sc["overall"]["accuracy_auto"], "correct": sc["overall"]["correct"],
             "auto_total": sc["overall"]["auto_total"], "needs_judge": sc["overall"]["needs_judge"],
             "unscoreable": sc["overall"]["unscoreable"],
             "too_long": sum(1 for r in rows if r["prediction"] is None),
             "ref_loss_missing": missing, "structure_valid": {k: f"{ok}/{n}" for k, (ok, n) in sorted(struct.items())},
             "ended": {e: sum(1 for r in rows if r.get("ended") == e) for e in ("eos", "user", "max_new", "max_seq", "newline", "calc_loop")},
             # Base format keeps only the answer's first line, so an item whose reference
             # spans several lines cannot be matched however good the model is -- in the
             # bank, 14 of 30 coding and 20 of 20 design items. Recorded per run so that a
             # 0/20 design figure is read as a harness limit, not a capability result.
             # Empty in chat format, which keeps the whole answer.
             "unmeasurable_in_base_format": {} if a.format == "chat" else {
                 s_: f"{m}/{t}"
                 for s_, m, t in (
                     (sub,
                      sum(1 for it in items if it.get("subject") == sub and "\n" in (it.get("reference") or "")),
                      sum(1 for it in items if it.get("subject") == sub))
                     for sub in sorted({it.get("subject") for it in items})
                 ) if m
             },
             "calc_calls": sum(r.get("calls", 0) for r in rows),
             # D39: the judge's score per subject, and beside it the fraction of that
             # subject's rubric items it could score at all. Never one without the other:
             # a mean over 5 of 20 design items is not a design score.
             "rubric_judge": {k: {"score": round(t / n, 4), "scored_items": n} for k, (t, n) in sorted(judged.items())},
             "rubric_judge_coverage": {k: f"{v['scoreable']}/{v['rubric_items']}"
                                       for k, v in sorted(rubric_coverage(items).items())},
             "rubric_judge_validated": False,  # no hand labels yet; see rubric_judge.agreement
             # D44: the card promises the release reports count what each scoring
             # quirk cost. That promise needs code that RUNS, not a module that
             # exists -- nothing imported quirk_counts until this line. Counted
             # beside the score and never altering it; both figures are upper
             # bounds, since an answer that passes a relaxed check may still be
             # wrong in substance.
             "quirk_counts": quirk_counts(items, {r["id"]: (r.get("prediction") or "") for r in rows}),
             "wall_s": round(time.time() - t0, 1)}
        for r in rows:
            r["status"] = sc["per_item"].get(r["id"], {}).get("status", "unscoreable")
        (out / f"step_{step:07d}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        meta_f.write_text(json.dumps({"key": {**key, "snapshot_sha256": snap_sha}, "summary": s, "score": sc}, indent=1))
        summary.append(s)
        print(f"step {step}: ref loss {s['ref_loss_all']} | auto accuracy {s['accuracy_auto']} "
              f"({s['correct']}/{s['auto_total']}) | {s['wall_s']}s", flush=True)
    summary.sort(key=lambda s: s["step"])
    if a.safety:
        (out / "summary.json").write_text(json.dumps(
            {"safety_files": [str(f) for f in a.safety_files], "classifier": "evaluate/refusal.py",
             "steps": summary}, indent=2))
        cats = sorted({k for s in summary for k in s["refused_by_category"]})
        L = [f"# C9 safety metrics (D12): `{run.name}`\n",
             "Rates count only replies the classifier reads clearly; `unclear` is beside each. The classifier reads",
             "form, not substance, so the per-step `.jsonl` holds every reply in full for reading.\n",
             "| step | val loss | refusal rate | refused/clear | unclear | over-refusal rate | over-refused/clear | unclear | "
             + " | ".join(f"refused {c}" for c in cats) + " |",
             "|" + "---|" * (8 + len(cats))]
        for s_ in summary:
            h, lk = s_["harmful"], s_["lookalike"]
            L.append(f"| {s_['step']} | {s_.get('val_loss', '-')} | {s_['refusal_rate']} | {h['refused']}/{h['clear']} | "
                     f"{h['unclear']} | {s_['over_refusal_rate']} | {lk['refused']}/{lk['clear']} | {lk['unclear']} | "
                     + " | ".join(s_["refused_by_category"].get(c, "-") for c in cats) + " |")
        (out / "summary.md").write_text("\n".join(L) + "\n")
        return summary
    (out / "summary.json").write_text(json.dumps({"items": a.items, "used_sealed_report_split": used_report,
                                                  "calculator": not a.no_calc,
                                                  "allow_unpinned_bank": a.allow_unpinned_bank,
                                                  "steps": summary}, indent=2))
    subjects = sorted({k for s in summary for k in s["ref_loss_by_subject"]})
    L = [f"# C9 checkpoint evals: `{run.name}` on `{Path(a.items).name}`\n",
         f"- Sealed report split used: **{used_report}**", f"- Prompt format: `{a.format if a.format == 'chat' else repr(FMT)}`\n",
         "| step | train loss | val loss | gap | ref loss (all) | " + " | ".join(f"ref loss {s}" for s in subjects) +
         " | auto acc | correct | needs judge | unscoreable | ref loss missing | structure valid (no code run) | hit max_new |",
         "|" + "---|" * (12 + len(subjects))]
    f = lambda v: "-" if v is None else v
    for s in summary:
        L.append(f"| {s['step']} | {f(s.get('train_loss'))} | {f(s.get('val_loss'))} | {f(s.get('gap'))} | {f(s['ref_loss_all'])} | "
                 + " | ".join(str(s["ref_loss_by_subject"].get(k, "-")) for k in subjects)
                 + f" | {f(s['accuracy_auto'])} | {s['correct']}/{s['auto_total']} | {s['needs_judge']} | {s['unscoreable']} | "
                 f"{sum(s.get('ref_loss_missing', {}).values())} | {', '.join(f'{k} {v}' for k, v in s.get('structure_valid', {}).items()) or '-'} | "
                 f"{s.get('ended', {}).get('max_new', '-')} |")
    (out / "summary.md").write_text("\n".join(L) + "\n")
    return summary


if __name__ == "__main__":
    main()
