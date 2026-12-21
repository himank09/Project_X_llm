"""Chunk C8 (D21, D23): build sft_data/train.jsonl and val.jsonl from the approved sources.

Inputs, all hash-pinned by data/c8_raw/MANIFEST.json (fetched by sft_data/fetch_c8.sh):
  - HuggingFaceTB/smol-smoltalk @ f73fe857d5 (Apache-2.0): general instructions and chat.
  - openai/gsm8k main/train @ 740312add8 (MIT): math word problems with worked steps.
and the authored sets in sft_data/authored/ (physics, design, refusals, look-alikes).
The held-out refusal and look-alike files are deliberately NOT read: C9 measures on them.

Output rows match train/sft/sft.py's format:
  {"id", "messages": [{"role": "user"|"assistant", "content": str | list}], "kind", "source"}
An assistant content list may hold {"calc": "<expression>"} pieces; train/sft/template.py renders
each as <|calc|> expression <|result|> calc.calc(expression) <|end_calc|> and always recomputes
the result, so the data cannot teach a result the tool would not produce.

Nothing here substitutes or silently drops: every exclusion is counted by reason and written to
sft_data/REPORT.md, and the run fails closed if a count looks wrong.

Usage:
  .venv/bin/python sft_data/prepare.py [--sample 100000] [--seq 1024] [--val-per-kind 400]
                                       [--raw data/c8_raw] [--out sft_data] [--workers 10]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pyarrow.parquet as pq  # noqa: E402

from calc.calc import calc, CalcError  # noqa: E402
from data.pipeline.core import scrub_pii  # noqa: E402
from tokenizer.bpe import Tokenizer  # noqa: E402
from train.sft import template  # noqa: E402

AUTHORED = ("physics.jsonl", "design.jsonl", "refusals.jsonl", "lookalikes.jsonl",
            # D40: recovery from a failed calculator call. Every failed call carries
            # train:false, so the broken expression is context, never a target.
            "calc_recovery.jsonl")
EVAL_FILES = ("eval/bank.jsonl", "eval/dev.jsonl", "eval/report.jsonl")

# GSM8K writes each arithmetic step as "<<expr=value>>value", sometimes with the value
# prefixed by a currency sign inside the sentence. Both the annotation and the duplicated
# value become one calc piece.
_ANNOT = re.compile(r"<<([^<>=]+)=([^<>]*)>>\s*\$?(-?[\d,]+(?:\.\d+)?)")
_BARE_ANNOT = re.compile(r"<<([^<>=]+)=([^<>]*)>>")
_FINAL = re.compile(r"^####\s*(.+?)\s*$", re.MULTILINE)


def write_jsonl(path: Path, rows: list[dict]) -> str:
    """Write JSONL and return its SHA-256. Refuses duplicate ids.

    U+2028 and U+2029 are valid inside a JSON string, but Python's str.splitlines() treats both
    as line breaks, so any line-based reader cuts such a record in half. Eight arrived with
    smol-smoltalk web text on 2026-12-21 and broke train/sft/sft.py on line 27,217. They are
    escaped here; every other character stays as written, so the file remains readable.
    """
    # Refuse duplicate ids here, at the one place every split is written, rather
    # than per source: train/sft/sft.py rejects them outright, so a duplicate that
    # reaches disk is only discovered when fine-tuning refuses to start. 45 did,
    # on 2026-12-21, found by review rather than by the build.
    ids = [r.get("id") for r in rows]
    if len(set(ids)) != len(ids):
        dupes = {i: n for i, n in Counter(ids).items() if n > 1}
        raise SystemExit(f"{path}: {len(dupes)} duplicate ids over {len(ids) - len(set(ids))} "
                         f"extra rows; train/sft/sft.py would refuse this file")
    text = "".join(
        json.dumps(r, ensure_ascii=False).replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
        + "\n" for r in rows)
    path.write_text(text, encoding="utf-8")
    if text.count("\n") != len(text.splitlines()):
        raise SystemExit(f"{path}: a written line still contains a character splitlines() breaks on")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _norm(s: str) -> str:
    return " ".join(s.split()).casefold()


def _num_eq(a: str, b: str) -> bool:
    """Compare GSM8K's annotated value with what calc/calc.py returns."""
    try:
        return abs(float(str(a).replace(",", "").lstrip("$")) - float(str(b).replace(",", ""))) < 1e-6
    except (TypeError, ValueError):
        return False


# ---------------------------------------------------------------- GSM8K -> calc pieces

def convert_gsm8k(question: str, answer: str) -> tuple[list | None, str]:
    """Return (assistant content pieces, "") or (None, reason) — never a silent fix."""
    if not _FINAL.search(answer):
        return None, "no_final_answer"
    final = _FINAL.search(answer).group(1).strip()
    body = _FINAL.sub("", answer).strip()

    pieces: list = []
    cursor = 0
    n_calls = 0
    for m in _ANNOT.finditer(body):
        expr, annotated, repeated = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        if not _num_eq(annotated, repeated):
            return None, "annotation_value_mismatch"
        try:
            ours = calc(expr)
        except CalcError:
            return None, "calc_rejected_expression"
        if ours == "error":
            # calc/calc.py reports an unevaluable expression as the literal "error" rather than
            # raising, so it must be checked explicitly; otherwise the item would be filed under
            # "disagrees with dataset", which would misstate why it was dropped.
            return None, "calc_rejected_expression"
        if not _num_eq(annotated, ours):
            # Our evaluator disagrees with the dataset. Dropping the item is the only honest
            # option: training on it would teach a result the tool will never return.
            return None, "calc_disagrees_with_dataset"
        before = body[cursor:m.start()]
        if before:
            pieces.append(before)
        pieces.append({"calc": expr})
        cursor = m.end()
        n_calls += 1

    if _BARE_ANNOT.search(body[cursor:]) or any(
        isinstance(p, str) and _BARE_ANNOT.search(p) for p in pieces
    ):
        return None, "unparsed_annotation_left"  # fail closed rather than ship "<<...>>" as text
    tail = body[cursor:]
    if tail:
        pieces.append(tail)
    if not n_calls:
        return None, "no_calculator_steps"

    pieces.append(f"\n\nThe answer is {final}.")
    merged: list = []
    for p in pieces:  # collapse adjacent strings so the rendered text reads naturally
        if isinstance(p, str) and merged and isinstance(merged[-1], str):
            merged[-1] += p
        else:
            merged.append(p)
    return merged, ""


# ---------------------------------------------------------------- smol-smoltalk

def _conv_hash(messages: list[dict]) -> str:
    payload = json.dumps([[m["role"], m["content"]] for m in messages], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _eligible(messages: list[dict]) -> tuple[bool, str]:
    roles = [m.get("role") for m in messages]
    if any(r not in ("user", "assistant") for r in roles):
        return False, "has_system_or_other_role"  # the C8 template represents user/assistant only
    if len(roles) < 2:
        return False, "too_few_turns"
    if roles[0] != "user" or roles[-1] != "assistant":
        return False, "does_not_start_user_end_assistant"
    if any(roles[i] == roles[i + 1] for i in range(len(roles) - 1)):
        return False, "roles_not_alternating"
    if any(not (m.get("content") or "").strip() for m in messages):
        return False, "empty_turn"
    return True, ""


def scan_smoltalk(paths: list[Path]) -> tuple[list[str], Counter]:
    """Pass 1: hash every eligible conversation; count why the rest were skipped."""
    hashes: list[str] = []
    why: Counter = Counter()
    for p in paths:
        f = pq.ParquetFile(p)
        for batch in f.iter_batches(batch_size=2000, columns=["messages"]):
            for row in batch.to_pylist():
                ok, reason = _eligible(row["messages"])
                if ok:
                    hashes.append(_conv_hash(row["messages"]))
                else:
                    why[reason] += 1
    return hashes, why


def collect_smoltalk(paths: list[Path], keep: set[str]) -> tuple[list[dict], int]:
    """Pass 2: re-read and keep exactly the selected conversations.

    -> (rows, duplicates dropped). smol-smoltalk repeats whole conversations, and
    the id is derived from the conversation hash, so emitting one row per parquet
    row produced rows sharing an id -- which train/sft/sft.py refuses outright.
    """
    out: list[dict] = []
    emitted: set[str] = set()
    dupes = 0
    for p in paths:
        f = pq.ParquetFile(p)
        for batch in f.iter_batches(batch_size=2000, columns=["messages", "source"]):
            for row in batch.to_pylist():
                ok, _ = _eligible(row["messages"])
                if not ok:
                    continue
                h = _conv_hash(row["messages"])
                if h not in keep:
                    continue
                if h in emitted:
                    dupes += 1
                    continue
                emitted.add(h)
                out.append({
                    "id": f"smoltalk-{h[:16]}",
                    "messages": [{"role": m["role"], "content": m["content"]} for m in row["messages"]],
                    "kind": "normal",
                    "source": f"smol-smoltalk/{row.get('source') or 'unknown'}",
                })
    return out, dupes


# ---------------------------------------------------------------- shared steps

def scrub_rows(rows: list[dict]) -> Counter:
    """Run C1's PII scrub over every string, in place. Returns the hit counts."""
    hits: Counter = Counter()
    for r in rows:
        for m in r["messages"]:
            c = m["content"]
            if isinstance(c, str):
                m["content"], n = scrub_pii(c)
                hits.update(n)
            else:
                new = []
                for piece in c:
                    if isinstance(piece, str):
                        t, n = scrub_pii(piece)
                        hits.update(n)
                        new.append(t)
                    else:
                        new.append(piece)
                m["content"] = new
    return hits


def eval_prompts() -> set[str]:
    out: set[str] = set()
    for rel in EVAL_FILES:
        p = ROOT / rel
        if not p.exists():
            raise SystemExit(f"{rel} is missing; decontamination cannot be verified, refusing to build")
        for line in p.read_text().split("\n"):
            if line.strip():
                item = json.loads(line)
                for key in ("prompt", "question", "input"):
                    if isinstance(item.get(key), str):
                        out.add(_norm(item[key]))
    return out


_TOK: Tokenizer | None = None


def _init_worker(tok_path: str) -> None:
    global _TOK
    _TOK = Tokenizer.load(tok_path)


def _render_len(row: dict) -> int:
    try:
        ids, _ = template.render(_TOK, row["messages"])
    except Exception:  # noqa: BLE001 — an unrenderable row must be dropped, not crash the build
        return -1
    return len(ids)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/c8_raw")
    ap.add_argument("--out", default="sft_data")
    ap.add_argument("--tokenizer", default="data/shards/tokenizer.json")
    ap.add_argument("--sample", type=int, default=100_000, help="smol-smoltalk conversations to keep")
    ap.add_argument("--seq", type=int, default=1024)
    ap.add_argument("--val-per-kind", type=int, default=400)
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()

    t0 = time.time()
    raw, out = ROOT / a.raw, ROOT / a.out
    manifest_path = raw / "MANIFEST.json"
    if not manifest_path.exists():
        raise SystemExit(f"{manifest_path} missing — run sft_data/fetch_c8.sh first")
    raw_manifest = json.loads(manifest_path.read_text())
    stats: dict = {"dropped": {}, "counts": {}}

    def log(msg: str) -> None:
        print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)

    # 1. authored -------------------------------------------------------------
    authored: list[dict] = []
    for name in AUTHORED:
        p = out / "authored" / name
        rows = [json.loads(l) for l in p.read_text().split("\n") if l.strip()]
        authored.extend(rows)
        stats["counts"][f"authored/{name}"] = len(rows)
    log(f"authored: {len(authored)} rows")

    # 2. smol-smoltalk --------------------------------------------------------
    smol_paths = sorted((raw / "smol_smoltalk").glob("*.parquet"))
    hashes, why = scan_smoltalk(smol_paths)
    stats["dropped"]["smoltalk_ineligible"] = dict(why)
    stats["counts"]["smoltalk_eligible"] = len(set(hashes))
    stats["counts"]["smoltalk_eligible_rows"] = len(hashes)
    log(f"smol-smoltalk: {len(hashes)} eligible of {len(hashes) + sum(why.values())}; skipped {dict(why)}")
    if len(hashes) < a.sample:
        raise SystemExit(f"only {len(hashes)} eligible conversations, fewer than --sample {a.sample}")
    # Deduplicate before selecting: scan_smoltalk appends one hash per parquet row,
    # so a conversation present k times contributed k identical hashes and the old
    # `set(sorted(hashes))` collapse could still leave the row count equal to
    # --sample, hiding the duplicates from the guard below.
    keep = set(sorted(set(hashes))[: a.sample])  # smallest hashes: deterministic, no cherry-picking
    smol, smol_dupes = collect_smoltalk(smol_paths, keep)
    stats["dropped"]["smoltalk_duplicate_conversation"] = smol_dupes
    if smol_dupes:
        log(f"smol-smoltalk: dropped {smol_dupes} repeat copies of selected conversations")
    if len(smol) != a.sample:
        raise SystemExit(f"selected {a.sample} hashes but collected {len(smol)} rows (hash collision?)")
    if len({r['id'] for r in smol}) != len(smol):
        raise SystemExit("smol-smoltalk rows still carry duplicate ids after deduplication")
    log(f"smol-smoltalk: kept {len(smol)}")

    # 3. gsm8k ----------------------------------------------------------------
    gsm_rows: list[dict] = []
    gsm_why: Counter = Counter()
    gsm_calls = 0
    for p in sorted((raw / "gsm8k").glob("*.parquet")):
        for row in pq.read_table(p).to_pylist():
            pieces, reason = convert_gsm8k(row["question"], row["answer"])
            if pieces is None:
                gsm_why[reason] += 1
                continue
            gsm_calls += sum(1 for x in pieces if isinstance(x, dict))
            gsm_rows.append({
                "id": "gsm8k-" + hashlib.sha256(row["question"].encode()).hexdigest()[:16],
                "messages": [{"role": "user", "content": row["question"]},
                             {"role": "assistant", "content": pieces}],
                "kind": "normal",
                "source": "gsm8k/main-train",
            })
    stats["dropped"]["gsm8k"] = dict(gsm_why)
    stats["counts"]["gsm8k_kept"] = len(gsm_rows)
    stats["counts"]["gsm8k_calc_calls"] = gsm_calls
    log(f"gsm8k: kept {len(gsm_rows)} with {gsm_calls} calculator calls; dropped {dict(gsm_why)}")

    rows = authored + smol + gsm_rows

    # 4. PII scrub ------------------------------------------------------------
    hits = scrub_rows(rows)
    stats["counts"]["pii_replacements"] = dict(hits)
    log(f"PII scrub: {dict(hits)}")

    # 5. decontamination ------------------------------------------------------
    # Three tests, because exact equality alone was weaker than both the consumer
    # and the pretraining corpus. train/sft/sft.py also refuses a bank prompt that
    # is merely *contained* in a training prompt, so a row this build accepted
    # could abort the fine-tuning run; and the project guardrail requires n-gram
    # overlap, which data/pipeline/core.py applies to the corpus and this did not.
    bank = eval_prompts()
    if not bank:
        raise SystemExit("decontamination: the eval bank parsed to zero prompts -- refusing to "
                         "build against an empty bank (schema drift or a truncated file?)")
    long_bank = [b for b in bank if len(b) >= 40]
    K = 13  # same n as data/pipeline/core.py's long-gram test

    def _grams(text: str, n: int = K) -> set:
        w = _norm(text).split()
        return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}

    bank_grams: set = set()
    for b in bank:
        bank_grams |= _grams(b)

    def _why(r: dict):
        for m in r["messages"]:
            if m["role"] != "user" or not isinstance(m["content"], str):
                continue
            u = _norm(m["content"])
            if u in bank:
                return "exact"
            if any(b in u for b in long_bank):
                return "contained"
            if bank_grams and _grams(m["content"]) & bank_grams:
                return f"ngram{K}"
        return None

    before = len(rows)
    reasons: Counter = Counter()
    keep = []
    for r in rows:
        w = _why(r)
        if w:
            reasons[w] += 1
        else:
            keep.append(r)
    rows = keep
    stats["dropped"]["eval_prompt_overlap"] = before - len(rows)
    stats["dropped"]["eval_prompt_overlap_by_test"] = dict(reasons)
    log(f"decontamination: dropped {before - len(rows)} against {len(bank)} eval prompts {dict(reasons)}")

    # 6. length ---------------------------------------------------------------
    tok_path = str(ROOT / a.tokenizer)
    with ProcessPoolExecutor(a.workers, initializer=_init_worker, initargs=(tok_path,)) as ex:
        lengths = list(ex.map(_render_len, rows, chunksize=200))
    kept, too_long, unrenderable = [], 0, 0
    for r, n in zip(rows, lengths):
        if n < 0:
            unrenderable += 1
        elif n > a.seq:
            too_long += 1
        else:
            kept.append(r)
    stats["dropped"]["too_long"] = too_long
    stats["dropped"]["unrenderable"] = unrenderable
    # Median over KEPT rows only. It used to be taken over every renderable row,
    # including the ~96k dropped for exceeding --seq, so the published "median"
    # described a population that is not in the dataset: 947 against a true mean
    # of 509 with a hard cap of 1024.
    good = [n for n in lengths if 0 < n <= a.seq]
    stats["counts"]["token_length"] = {
        "median": (sorted(good)[len(good) // 2] if good else 0),
        "max_kept": max((n for n in lengths if 0 < n <= a.seq), default=0),
        "total_tokens": sum(n for n in lengths if 0 < n <= a.seq),
    }
    rows = kept
    log(f"length: dropped {too_long} over {a.seq} tokens and {unrenderable} unrenderable; {len(rows)} remain")

    # 7. split ----------------------------------------------------------------
    import random
    rng = random.Random(a.seed)
    by_kind: dict[str, list[dict]] = {}
    for r in rows:
        by_kind.setdefault(r["kind"], []).append(r)
    val: list[dict] = []
    for kind, group in sorted(by_kind.items()):
        group.sort(key=lambda r: r["id"])
        rng.shuffle(group)
        take = min(a.val_per_kind, len(group) // 10)
        val.extend(group[:take])
        by_kind[kind] = group[take:]
    train = [r for group in by_kind.values() for r in group]
    rng.shuffle(train)

    vp = {_norm(m["content"]) for r in val for m in r["messages"]
          if m["role"] == "user" and isinstance(m["content"], str)}
    tp = {_norm(m["content"]) for r in train for m in r["messages"]
          if m["role"] == "user" and isinstance(m["content"], str)}
    clash = vp & tp
    if clash:
        before_rows = len(train)
        train = [r for r in train if not any(
            _norm(m["content"]) in clash for m in r["messages"]
            if m["role"] == "user" and isinstance(m["content"], str))]
        # Both numbers, because they differ by two orders of magnitude: smol-smoltalk
        # repeats prompts heavily, so a few clashing prompts cost thousands of rows.
        # Recording only the prompt count reported 27 while 4,996 rows were removed.
        stats["dropped"]["train_val_prompt_clash"] = len(clash)
        stats["dropped"]["train_val_prompt_clash_rows"] = before_rows - len(train)
        log(f"split: removed {before_rows - len(train)} train rows carrying "
            f"{len(clash)} prompts that also appear in val")

    # 8. write ----------------------------------------------------------------
    train_sha = write_jsonl(out / "train.jsonl", train)
    val_sha = write_jsonl(out / "val.jsonl", val)
    stats["counts"]["train"] = len(train)
    stats["counts"]["val"] = len(val)
    stats["counts"]["train_by_kind"] = dict(Counter(r["kind"] for r in train))
    stats["counts"]["val_by_kind"] = dict(Counter(r["kind"] for r in val))
    stats["counts"]["train_by_source"] = dict(Counter(r["source"].split("/")[0] for r in train))

    report = out / "REPORT.md"
    report.write_text(
        "# C8 instruction-tuning data\n\n"
        f"Built {time.strftime('%Y-%m-%d %H:%M %Z')} by `sft_data/prepare.py` "
        f"in {time.time() - t0:.0f} s.\n\n"
        f"- `train.jsonl`: **{len(train)}** conversations, sha256 `{train_sha}`\n"
        f"- `val.jsonl`: **{len(val)}** conversations, sha256 `{val_sha}`\n"
        f"- Tokenizer: `{a.tokenizer}`; conversations over `seq={a.seq}` tokens dropped.\n\n"
        "## Counts\n\n```json\n" + json.dumps(stats["counts"], indent=2) + "\n```\n\n"
        "## Every exclusion, by reason\n\n```json\n" + json.dumps(stats["dropped"], indent=2) + "\n```\n\n"
        "## Sources\n\n```json\n" + json.dumps(raw_manifest["sources"], indent=2) + "\n```\n\n"
        "Held-out refusal and look-alike sets are excluded by construction; C9 measures on them.\n"
    )
    (out / "MANIFEST.json").write_text(json.dumps({
        "built_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "train": {"rows": len(train), "sha256": train_sha},
        "val": {"rows": len(val), "sha256": val_sha},
        "args": vars(a), "stats": stats, "raw_sources": raw_manifest["sources"],
    }, indent=2) + "\n")
    log(f"wrote {len(train)} train / {len(val)} val rows -> {out}")
    log(f"train by kind: {stats['counts']['train_by_kind']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
