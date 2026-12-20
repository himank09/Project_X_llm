"""Independent C4 verification (Rook). Separate code from prep/pretokenize.py.

1. Every shard's SHA-256 matches the manifest (hashlib over the raw file).
2. Tokenizer: hash matches; 16 specials in the D23 order; calc tokens present; eos id matches.
3. Document counts: EOS count in train shards == sum(docs_selected * passes); in val == sum(docs_selected).
4. Content: every val doc and 3,000 random train docs decode to text that exists, exactly, in C1's
   cleaned output for the right source and split (by SHA-1 of the text); train docs are never val docs.
5. Spans: train_spans cover the stream contiguously, in mix order, with the reported token counts.
6. Doc filter (D27), when the manifest records one: the full decoded text of every filtered source's
   train span, and of the whole val stream, has zero pattern matches in filtered sources.

Usage: python prep/verify_c4_output.py [shard_dir]   (default data/shards)
"""
import gzip
import hashlib
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tokenizer.bpe import Tokenizer  # noqa: E402

SH = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "data" / "shards"
CLEAN = ROOT / "data" / "clean"
fails = []


def check(cond, msg):
    print(("ok    " if cond else "FAIL  ") + msg, flush=True)
    if not cond:
        fails.append(msg)


def hash_part(path):
    out = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            out.append(hashlib.sha1(json.loads(line)["text"].encode("utf-8")).digest())
    return str(path), out


def _grep_chunk(args):
    """Decode token ids [a, b) of one shard file with a byte table and count pattern matches."""
    file, a, b, tok_file, pattern = args
    tok = Tokenizer.load(tok_file)
    tb = tok._id_to_bytes
    L = np.array([len(x) for x in tb], dtype=np.int64)
    off = np.concatenate([[0], np.cumsum(L)[:-1]])
    blob = np.frombuffer(b"".join(tb), dtype=np.uint8)
    arr = np.memmap(file, dtype=np.uint16, mode="r")[a:b].astype(np.int64)
    n = 0
    for i in range(0, len(arr), 5_000_000):
        c = arr[i:i + 5_000_000]
        lens = L[c]
        starts = off[c]
        idx = np.repeat(starts - np.concatenate([[0], np.cumsum(lens)[:-1]]), lens) + np.arange(lens.sum())
        n += len(re.findall(pattern, blob[idx].tobytes().decode("utf-8", errors="replace"), re.IGNORECASE))
    return n


def main():
    man = json.loads((SH / "manifest.json").read_text())
    rep = json.loads((SH / "REPORT.json").read_text())

    # 1. shard hashes
    bad = []
    for s in man["shards"]:
        h = hashlib.sha256((SH / s["file"]).read_bytes()).hexdigest()
        if h != s["sha256"]:
            bad.append(s["file"])
    check(not bad, f"{len(man['shards'])} shard hashes match the manifest (bad: {bad[:3]})")

    # 2. tokenizer
    tok_path = SH / man["tokenizer_file"]
    check(hashlib.sha256(tok_path.read_bytes()).hexdigest() == man["tokenizer_sha256"], "tokenizer hash matches")
    tok = Tokenizer.load(str(tok_path))
    want = ["<|bos|>", "<|eos|>", "<|user|>", "<|assistant|>", "<|pad|>", "<|calc|>", "<|result|>", "<|end_calc|>"] + \
           [f"<|reserved_{i}|>" for i in range(8)]
    ids = [tok.special_id(t) for t in want]
    check(ids == list(range(tok.vocab_size - 16, tok.vocab_size)), f"16 specials at ids {ids[0]}..{ids[-1]} in D23 order")
    check(tok.vocab_size == 32768 and man["eos_id"] == tok.special_id("<|eos|>"), f"vocab 32768, eos {man['eos_id']}")
    check(tok.encode("<|calc|>2+2<|result|>") == tok.encode("<|calc|>2+2<|result|>", allow_special=False)
          and tok.special_id("<|calc|>") not in tok.encode("<|calc|>2+2"), "typed <|calc|> stays text")

    # load shards per split
    def stream(split):
        parts = [np.fromfile(SH / s["file"], dtype="<u2") for s in man["shards"] if s["split"] == split]
        return np.concatenate(parts)

    eos = man["eos_id"]
    tr, va = stream("train"), stream("val")
    # 3. counts
    want_tr = sum(x["train"]["docs_selected"] * x["train"]["passes"] for x in rep["sources"].values())
    want_va = sum(x["val"]["docs_selected"] for x in rep["sources"].values())
    check(int((tr == eos).sum()) == want_tr, f"train docs {int((tr == eos).sum()):,} == report {want_tr:,}")
    check(int((va == eos).sum()) == want_va, f"val docs {int((va == eos).sum()):,} == report {want_va:,}")
    check(len(tr) == rep["train_tokens_total"], f"train tokens {len(tr):,} == report {rep['train_tokens_total']:,}")
    check(int(tr.max()) < 32768 and int(va.max()) < 32768, "all ids < vocab")

    # 5. spans
    spans = man["train_spans"]
    contiguous = all(a["end"] == b["start"] for a, b in zip(spans, spans[1:])) and spans[0]["start"] == 0 and spans[-1]["end"] == len(tr)
    check(contiguous, f"{len(spans)} train spans contiguous over the stream")
    for s, x in rep["sources"].items():
        n = sum(sp["end"] - sp["start"] for sp in spans if sp["source"] == s)
        check(n == x["train"]["actual_tokens"], f"span tokens {s} {n:,} == report")
    vd = np.asarray(man["val_docs"])
    check(int(vd[:, 1].sum()) == len(va), f"val_docs lengths sum {int(vd[:, 1].sum()):,} == val tokens {len(va):,}")

    # 4. content: hash all C1 docs per (source, split)
    parts = sorted(CLEAN.glob("*/*/part-*.jsonl.gz"))
    print(f"hashing {len(parts)} C1 part files ...", flush=True)
    known = {}
    with ProcessPoolExecutor(8) as ex:
        for path, hs in ex.map(hash_part, parts):
            p = Path(path)
            key = (p.parent.parent.name, p.parent.name)
            known.setdefault(key, set()).update(hs)
    print({f"{k[0]}/{k[1]}": len(v) for k, v in sorted(known.items())}, flush=True)

    def docs_at(arr, starts):
        cuts = np.flatnonzero(arr == eos)
        out = []
        for st in starts:
            k = int(np.searchsorted(cuts, st))  # the doc containing position st ends at cuts[k]
            a = int(cuts[k - 1]) + 1 if k else 0
            out.append((a, arr[a:int(cuts[k])].tolist()))
        return out

    src_names = man["val_sources"]
    starts = np.concatenate([[0], np.flatnonzero(va == eos)[:-1] + 1])
    miss = wrong = 0
    for (a, d), (si, n) in zip(docs_at(va, starts), man["val_docs"]):
        h = hashlib.sha1(tok.decode(d).encode("utf-8")).digest()
        if h not in known.get((src_names[si], "val"), ()):
            miss += 1
            if any(h in known[(s, "val")] for s in src_names if (s, "val") in known):
                wrong += 1
        if len(d) + 1 != n:
            wrong += 1
    check(miss == 0 and wrong == 0, f"all {len(starts):,} val docs decode to C1 val text of their recorded source (miss {miss}, wrong {wrong})")

    rng = np.random.default_rng(2026)
    pos = rng.integers(0, len(tr), 3000)
    span_src = lambda p: next(sp["source"] for sp in spans if sp["start"] <= p < sp["end"])
    miss = in_val = 0
    for (a, d) in docs_at(tr, pos):
        h = hashlib.sha1(tok.decode(d).encode("utf-8")).digest()
        s = span_src(a)
        if h not in known.get((s, "train"), ()):
            miss += 1
        if any(h in known[(x, "val")] for x in src_names):
            in_val += 1
    check(miss == 0, f"3,000 random train docs decode to C1 train text of their span's source (miss {miss})")
    check(in_val == 0, f"none of them is a val doc ({in_val})")
    # 6. doc filter (D27)
    flt = man.get("doc_filter")
    if flt:
        # global train offsets -> (file, a, b) pieces, chunked for parallelism
        files, pos = [], 0
        for sh in [x for x in man["shards"] if x["split"] == "train"]:
            files.append((str(SH / sh["file"]), pos, pos + sh["tokens"])); pos += sh["tokens"]
        jobs, where = [], []
        for sp in man["train_spans"]:
            if sp["source"] not in flt["sources"] or sp["pass"] != 0:
                continue
            for f, fa, fb in files:
                a, b = max(sp["start"], fa), min(sp["end"], fb)
                for x in range(a, b, 50_000_000):
                    jobs.append((f, x - fa, min(b, x + 50_000_000) - fa, str(tok_path), flt["pattern"])); where.append(sp["source"])
        for sh in [x for x in man["shards"] if x["split"] == "val"]:
            jobs.append((str(SH / sh["file"]), 0, sh["tokens"], str(tok_path), flt["pattern"])); where.append("val (all sources)")
        with ProcessPoolExecutor(10) as ex:
            counts = list(ex.map(_grep_chunk, jobs))
        tot = {}
        for w, c in zip(where, counts):
            tot[w] = tot.get(w, 0) + c
        ntok = sum(b - a for _, a, b, _, _ in jobs)
        print(f"      scanned {ntok:,} tokens in {len(jobs)} pieces: {tot}")
        for w in flt["sources"]:
            check(tot.get(w, -1) == 0, f"filter {flt['name']}: 0 matches in the full {w} train text")
        # val: matches can only come from unfiltered sources; locate any per val doc
        vd, vs = man["val_docs"], man["val_sources"]
        arr = np.concatenate([np.memmap(SH / x["file"], dtype=np.uint16, mode="r") for x in man["shards"] if x["split"] == "val"])
        p, bad_v = 0, 0
        for src_i, n in vd:
            if vs[src_i] in flt["sources"] and re.search(flt["pattern"], tok.decode(arr[p:p + n - 1].tolist()), re.IGNORECASE):
                bad_v += 1
            p += n
        check(bad_v == 0, f"filter {flt['name']}: 0 val docs of filtered sources match ({bad_v})")
        dropped = {s: {sp: r[sp].get("docs_dropped_filter") for sp in ("train", "val")} for s, r in rep["sources"].items()}
        print(f"      docs dropped by the filter (C4 report): {dropped}")

    print("RESULT", "PASS" if not fails else f"FAIL ({len(fails)}): {fails}", flush=True)
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
