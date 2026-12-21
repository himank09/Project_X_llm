"""C1 Part B orchestration (contracts D1 + D1a): steps 1-7 over data/raw/ -> data/clean/.

Usage:
  .venv/bin/python data/pipeline/run.py all [--workers 10]    # needs every source's raw DONE marker
  .venv/bin/python data/pipeline/run.py phase1 [--workers 10] # extract+split+clean+features for sources already DONE

Phases (each resumable, idempotent per shard, with a marker when finished):
  phase1  read raw docs -> step 1 split flag, step 2 clean, plus dedup/contamination features
  freeze  step 1: write data/val_ids/ (fails on mismatch), and the >5% cleaning-loss stop check
  phase2  step 3 exact + near-duplicate removal (prose and code separately), step 4 contamination
  phase3  step 5 personal-data scrub, sort each shard by id
  phase4  step 6 merge into data/clean/<source>/{train,val}/part-NNNNN.jsonl.gz
  phase5  step 7 MANIFEST.json, REPORT.md, minimum-size stop check
"""

from __future__ import annotations

import argparse
import glob
import gzip
import hashlib
import heapq
import io
import json
import multiprocessing as mp
import os
import sys
import time

if os.environ.get("PYTHONHASHSEED") != "0":  # deterministic str hashing for token hashes (core.py)
    os.environ["PYTHONHASHSEED"] = "0"
    os.execv(sys.executable, [sys.executable] + sys.argv)

import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from data.pipeline import core as C  # noqa: E402

PART_LIMIT = 256 * 1024 * 1024  # bytes of uncompressed JSONL per output part
CLEAN_LOSS_STOP = 0.05
MIN_TRAIN_BYTES = {"fineweb_edu": 1.70e9, "cosmopedia_v2": 0.76e9, "finemath": 0.57e9,
                   "stack_edu": 0.38e9, "wikipedia": 0.26e9}
PARQUET_SOURCES = ("fineweb_edu", "cosmopedia_v2", "finemath", "wikipedia")
RAW_DIR_OF = {s: s for s in PARQUET_SOURCES} | {"openstax": "openstax", "stack_edu": "stack_edu"}


class Paths:
    def __init__(self, data_dir: str, eval_bank: str):
        self.data = data_dir
        self.raw = os.path.join(data_dir, "raw")
        self.clean = os.path.join(data_dir, "clean")
        self.work = os.path.join(data_dir, "clean", "_work")
        self.val = os.path.join(data_dir, "val_ids")
        self.logs = os.path.join(data_dir, "logs")
        self.eval_bank = eval_bank
        for d in (self.clean, self.work, self.logs):
            os.makedirs(d, exist_ok=True)


class Log:
    def __init__(self, path: str, quiet: bool = False):
        self.f = open(path, "a")
        self.quiet = quiet

    def __call__(self, msg: str):
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
        self.f.write(line + "\n")
        self.f.flush()
        if not self.quiet:
            print(line, flush=True)


def _atomic_write(path: str, data: bytes):
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _gz_bytes(text_iter) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=6) as g:
        for t in text_iter:
            g.write(t.encode("utf-8"))
    return buf.getvalue()


def _det_rank(doc_id: str) -> str:
    return hashlib.sha256(("sample:" + doc_id).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- shards and raw readers

def list_shards(P: Paths, sources) -> list[tuple[str, str, int]]:
    """(source, path, unit). Parquet: one shard per row group. OpenStax: one per book. Stack-Edu: one per part."""
    import pyarrow.parquet as pq
    out = []
    for s in sources:
        rd = os.path.join(P.raw, RAW_DIR_OF[s])
        if s in PARQUET_SOURCES:
            for f in sorted(glob.glob(os.path.join(rd, "*.parquet"))):
                for rg in range(pq.ParquetFile(f).metadata.num_row_groups):
                    out.append((s, f, rg))
        elif s == "openstax":
            for f in sorted(glob.glob(os.path.join(rd, "books", "*.txt"))):
                ok, _ = C.book_is_english(open(f, encoding="utf-8", errors="replace").read())
                if ok:
                    out.append((s, f, 0))
        elif s == "stack_edu":
            out += [(s, f, 0) for f in sorted(glob.glob(os.path.join(rd, "content", "part-*.jsonl.gz")))]
    return out


def excluded_books(P: Paths) -> list[dict]:
    """OpenStax books dropped whole by the book-level English gate, with their scores."""
    out = []
    for f in sorted(glob.glob(os.path.join(P.raw, "openstax", "books", "*.txt"))):
        text = open(f, encoding="utf-8", errors="replace").read()
        ok, share = C.book_is_english(text)
        if not ok:
            out.append({"book": os.path.basename(f), "english_share": round(share, 4), "bytes": len(text.encode("utf-8"))})
    return out


def shard_key(source: str, path: str, unit: int) -> str:
    return f"{source}__{os.path.basename(path)}__{unit:05d}"


def iter_raw(P: Paths, source: str, path: str, unit: int):
    """Yield (doc_id, text, meta) for one shard."""
    stem = os.path.basename(path).split(".")[0]
    if source in PARQUET_SOURCES:
        import pyarrow.parquet as pq
        pf = pq.ParquetFile(path)
        names = pf.schema_arrow.names
        cols = ["text"] + (["id"] if "id" in names else [])
        offset = sum(pf.metadata.row_group(i).num_rows for i in range(unit))
        tbl = pf.read_row_group(unit, columns=cols).to_pydict()
        ids = tbl.get("id")
        lic = C.SOURCE_LICENSE[source][0]
        for i, text in enumerate(tbl["text"]):
            row = offset + i
            native = str(ids[i]) if ids is not None else f"{stem}:{row}"
            yield f"{source}:{native}", text or "", {"license": lic, "file": os.path.basename(path), "row": row}
    elif source == "openstax":
        lic_path = os.path.join(P.raw, "openstax", "licenses.json")
        lic = json.load(open(lic_path)).get(stem, {}) if os.path.exists(lic_path) else {}
        text = open(path, encoding="utf-8", errors="replace").read()
        for ci, chunk in enumerate(C.openstax_chunks(text)):
            yield (f"openstax:{stem}:{ci}", chunk,
                   {"license": lic.get("license", "unknown"), "title": lic.get("title"), "file": os.path.basename(path), "row": ci})
    elif source == "stack_edu":
        with gzip.open(path, "rt", encoding="utf-8") as f:
            for row, line in enumerate(f):
                r = json.loads(line)
                yield (f"stack_edu:{r['blob_id']}", r.get("text") or "",
                       {"license": r.get("license_type"), "repo": r.get("repo"), "path": r.get("path"),
                        "file": os.path.basename(path), "row": row})


# ---------------------------------------------------------------- phase 1 (worker)

_CONTAM = None


def _init_worker(eval_bank: str):
    global _CONTAM
    items = [json.loads(l) for l in open(eval_bank, encoding="utf-8")]
    _CONTAM = C.Contamination(items)


def phase1_shard(args):
    data_dir, eval_bank, source, path, unit = args
    P = Paths(data_dir, eval_bank)
    key = shard_key(source, path, unit)
    d = os.path.join(P.work, source)
    os.makedirs(d, exist_ok=True)
    res_path = os.path.join(d, key + ".p1.json")
    if os.path.exists(res_path):
        return json.load(open(res_path))
    is_code = source in C.CODE_SOURCES
    n_in, drops, val_ids, lines = 0, {"too_short": 0, "too_long": 0, "not_english": 0}, [], []
    ids, vals, eks, sigs, has_sh, contam = [], [], [], [], [], {}
    in_bytes = 0
    for doc_id, text, meta in iter_raw(P, source, path, unit):
        n_in += 1
        in_bytes += len(text.encode("utf-8"))
        v = C.is_val(doc_id)
        if v:
            val_ids.append(doc_id)
        t, reason = C.clean(text, is_code)
        if t is None:
            drops[reason] += 1
            continue
        toks = C.tokens(t)
        th = C.token_hashes(toks)
        sh = C.ngram_hashes(th, 5)
        hits = _CONTAM.hits(toks, th)
        if hits:
            contam[str(len(ids))] = sorted(hits)
        ids.append(doc_id)
        vals.append(v)
        eks.append(np.frombuffer(C.exact_key(t), dtype=np.uint8))
        sigs.append(C.minhash(sh))
        has_sh.append(len(sh) > 0)
        lines.append(C.doc_line({"id": doc_id, "source": source, "text": t, "meta": meta}))
    _atomic_write(os.path.join(d, key + ".docs.jsonl.gz"), _gz_bytes(lines))
    feat = io.BytesIO()
    np.savez(feat, ids=np.array(ids, dtype=str), val=np.array(vals, dtype=bool),
             ek=np.array(eks, dtype=np.uint8).reshape(-1, 16), sig=np.array(sigs, dtype=np.uint32).reshape(-1, C.NUM_PERM),
             has_sh=np.array(has_sh, dtype=bool))
    _atomic_write(os.path.join(d, key + ".feat.npz"), feat.getvalue())
    res = {"key": key, "source": source, "n_in": n_in, "in_bytes": in_bytes, "drops": drops, "n_out": len(ids),
           "val_ids": sorted(val_ids), "contam": contam}
    _atomic_write(res_path, json.dumps(res, sort_keys=True).encode())  # marker: written last
    return res


# ---------------------------------------------------------------- phase 2 (global per kind)

class UF:
    def __init__(self, n):
        self.p = np.arange(n)

    def find(self, x):
        p = self.p
        r = x
        while p[r] != r:
            r = p[r]
        while p[x] != r:
            p[x], x = r, p[x]
        return r

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def _resolve(groups, ids, val, keep_reason, reason_code):
    """D1 step 3 rule per duplicate group: val always kept; a train doc in a group with any val doc is dropped;
    otherwise keep the train doc with the smallest id."""
    for g in groups:
        if len(g) < 2:
            continue
        tr = [i for i in g if not val[i]]
        if not tr:
            continue
        if any(val[i] for i in g):
            drop = tr
        else:
            keep = min(tr, key=lambda i: ids[i])
            drop = [i for i in tr if i != keep]
        for i in drop:
            if keep_reason[i] == 0:
                keep_reason[i] = reason_code


def phase2_kind(P: Paths, kind_sources, results, log) -> dict:
    keys = [r["key"] for r in results if r["source"] in kind_sources]
    feats = [np.load(os.path.join(P.work, k.split("__")[0], k + ".feat.npz")) for k in keys]
    sizes = [len(f["ids"]) for f in feats]
    N = sum(sizes)
    log(f"phase2 kind={'/'.join(kind_sources)}: {N} docs in {len(keys)} shards")
    ids = np.concatenate([f["ids"] for f in feats]) if N else np.array([], dtype=str)
    val = np.concatenate([f["val"] for f in feats]) if N else np.array([], dtype=bool)
    has_sh = np.concatenate([f["has_sh"] for f in feats]) if N else np.array([], dtype=bool)
    sig = np.empty((N, C.NUM_PERM), dtype=np.uint32)
    ek = np.empty((N, 16), dtype=np.uint8)
    o = 0
    for f, n in zip(feats, sizes):
        sig[o:o + n] = f["sig"]
        ek[o:o + n] = f["ek"]
        o += n
    del feats
    reason = np.zeros(N, dtype=np.int8)  # 0 keep, 1 exact dup, 2 near dup, 3 contamination
    ids_l = ids.tolist()
    val_l = val.tolist()
    # exact
    t0 = time.time()
    if N:
        _, inv, cnt = np.unique(ek.view("V16").ravel(), return_inverse=True, return_counts=True)
        dup_groups = np.nonzero(cnt > 1)[0]
        order = np.argsort(inv, kind="stable")
        starts = np.concatenate([[0], np.cumsum(cnt)])
        groups = [order[starts[g]:starts[g + 1]].tolist() for g in dup_groups]
        _resolve(groups, ids_l, val_l, reason, 1)
    n_exact = int((reason == 1).sum())
    log(f"phase2 exact dedup: dropped {n_exact} in {time.time() - t0:.1f}s")
    # near (LSH 16 bands x 8 rows, verify estimated Jaccard >= 0.8)
    t0 = time.time()
    cand = np.nonzero((reason == 0) & has_sh)[0]
    uf = UF(N)
    n_edges = n_checked = 0
    rank = np.argsort(np.argsort(ids, kind="stable"), kind="stable") if N else np.array([], dtype=np.int64)
    for b in range(C.BANDS):
        band = sig[cand, b * C.ROWS:(b + 1) * C.ROWS].astype(np.uint64)
        bk = np.zeros(len(cand), dtype=np.uint64)
        with np.errstate(over="ignore"):
            for j in range(C.ROWS):
                bk = bk * C._P + band[:, j]
        o = np.argsort(bk, kind="stable")
        sk = bk[o]
        bounds = np.nonzero(np.diff(sk))[0] + 1
        for run in np.split(o, bounds):
            if len(run) < 2:
                continue
            m = cand[run]
            m = m[np.argsort(rank[m])]
            S = sig[m]
            if len(m) <= 100:
                sim = (S[:, None, :] == S[None, :, :]).mean(-1)
                ii, jj = np.nonzero(np.triu(sim >= 0.8, 1))
                n_checked += len(m) * (len(m) - 1) // 2
                for a, c in zip(ii.tolist(), jj.tolist()):
                    uf.union(int(m[a]), int(m[c]))
                    n_edges += 1
            else:  # large bucket: greedy representatives, so cost stays linear in bucket size
                reps: list[int] = []
                for x in range(len(m)):
                    if reps:
                        s = (S[reps] == S[x]).mean(-1)
                        n_checked += len(reps)
                        best = int(np.argmax(s))
                        if s[best] >= 0.8:
                            uf.union(int(m[reps[best]]), int(m[x]))
                            n_edges += 1
                            continue
                    if len(reps) < 1000:
                        reps.append(x)
        log(f"phase2 near dedup band {b + 1}/{C.BANDS}: verified edges so far {n_edges}")
    comps: dict[int, list[int]] = {}
    for i in cand.tolist():
        comps.setdefault(uf.find(i), []).append(i)
    _resolve([g for g in comps.values() if len(g) > 1], ids_l, val_l, reason, 2)
    n_near = int((reason == 2).sum())
    log(f"phase2 near dedup: {n_checked} pair checks, {n_edges} verified edges, dropped {n_near} in {time.time() - t0:.1f}s")
    # contamination (train and val)
    o = 0
    contam_items: dict[str, dict[str, int]] = {}
    n_contam = 0
    for k, n, r in zip(keys, sizes, [r for r in results if r["source"] in kind_sources]):
        for idx, items in r["contam"].items():
            gi = o + int(idx)
            if reason[gi] == 0:
                reason[gi] = 3
                n_contam += 1
                for it in items:
                    contam_items.setdefault(r["source"], {}).setdefault(it, 0)
                    contam_items[r["source"]][it] += 1
        o += n
    log(f"phase2 contamination: dropped {n_contam}")
    o = 0
    for k, n in zip(keys, sizes):
        _atomic_write(os.path.join(P.work, k.split("__")[0], k + ".keep.npy"), _npy_bytes(reason[o:o + n]))
        o += n
    per_src = {}
    o = 0
    for k, n, r in zip(keys, sizes, [r for r in results if r["source"] in kind_sources]):
        s = per_src.setdefault(r["source"], {"exact_dup": 0, "near_dup": 0, "contamination": 0})
        seg = reason[o:o + n]
        s["exact_dup"] += int((seg == 1).sum())
        s["near_dup"] += int((seg == 2).sum())
        s["contamination"] += int((seg == 3).sum())
        o += n
    return {"per_source": per_src, "contam_items": contam_items, "pair_checks": n_checked, "edges": n_edges}


def _npy_bytes(a) -> bytes:
    b = io.BytesIO()
    np.save(b, a)
    return b.getvalue()


# ---------------------------------------------------------------- phase 3 (worker)

def phase3_shard(args):
    data_dir, eval_bank, key = args
    P = Paths(data_dir, eval_bank)
    source = key.split("__")[0]
    d = os.path.join(P.work, source)
    res_path = os.path.join(d, key + ".p3.json")
    if os.path.exists(res_path):
        return json.load(open(res_path))
    keep = np.load(os.path.join(d, key + ".keep.npy"))
    out = {"train": [], "val": []}
    pii = {"email": 0, "phone": 0, "ip": 0}
    pii_samples, doc_samples = [], []
    with gzip.open(os.path.join(d, key + ".docs.jsonl.gz"), "rt", encoding="utf-8") as f:
        for i, line in enumerate(f):
            if keep[i] != 0:
                continue
            doc = json.loads(line)
            new, cnt = C.scrub_pii(doc["text"])
            for k2, v2 in cnt.items():
                pii[k2] += v2
            if new != doc["text"]:
                pos = next(j for j, (a, b) in enumerate(zip(doc["text"], new)) if a != b) if any(
                    a != b for a, b in zip(doc["text"], new)) else min(len(doc["text"]), len(new))
                pii_samples.append((_det_rank(doc["id"]), doc["id"], doc["text"][max(0, pos - 60):pos + 80],
                                    new[max(0, pos - 60):pos + 80]))
                doc["text"] = new
            split = "val" if C.is_val(doc["id"]) else "train"
            if split == "train":
                doc_samples.append((_det_rank(doc["id"]), doc["id"], doc["text"][:300]))
            out[split].append((doc["id"], C.doc_line(doc)))
    stats = {}
    for split, rows in out.items():
        rows.sort(key=lambda r: r[0])
        _atomic_write(os.path.join(d, f"{key}.{split}.sorted.jsonl.gz"), _gz_bytes(r[1] for r in rows))
        stats[split] = {"docs": len(rows), "text_bytes": sum(len(json.loads(r[1])["text"].encode("utf-8")) for r in rows)}
    res = {"key": key, "source": source, "stats": stats, "pii": pii,
           "pii_samples": sorted(pii_samples)[:20], "doc_samples": sorted(doc_samples)[:10]}
    _atomic_write(res_path, json.dumps(res, sort_keys=True).encode())
    return res


# ---------------------------------------------------------------- phase 4 (merge)

def phase4_source_split(P: Paths, source: str, split: str, keys: list[str], log) -> dict:
    out_dir = os.path.join(P.clean, source, split)
    marker = os.path.join(out_dir, "_DONE.json")
    if os.path.exists(marker):
        return json.load(open(marker))
    os.makedirs(out_dir, exist_ok=True)
    for old in glob.glob(os.path.join(out_dir, "part-*.jsonl.gz")):
        os.remove(old)  # our own partial output from an interrupted run
    files = [gzip.open(os.path.join(P.work, source, f"{k}.{split}.sorted.jsonl.gz"), "rt", encoding="utf-8") for k in keys]
    merged = heapq.merge(*[((json.loads(l)["id"], l) for l in f) for f in files])
    part, cur, cur_bytes, n_docs, parts, prev = 0, [], 0, 0, [], None
    def flush():
        nonlocal part, cur, cur_bytes
        if not cur:
            return
        name = f"part-{part:05d}.jsonl.gz"
        _atomic_write(os.path.join(out_dir, name), _gz_bytes(cur))
        parts.append(name)
        part, cur, cur_bytes = part + 1, [], 0
    for doc_id, line in merged:
        if prev is not None and doc_id <= prev:
            raise RuntimeError(f"STOP: duplicate or unsorted id in {source}/{split}: {doc_id}")
        prev = doc_id
        b = len(line.encode("utf-8"))
        if cur and cur_bytes + b > PART_LIMIT:
            flush()
        cur.append(line)
        cur_bytes += b
        n_docs += 1
    flush()
    for f in files:
        f.close()
    res = {"source": source, "split": split, "docs": n_docs, "parts": parts}
    _atomic_write(marker, json.dumps(res, sort_keys=True).encode())
    log(f"phase4 {source}/{split}: {n_docs} docs in {len(parts)} parts")
    return res


# ---------------------------------------------------------------- driver

def _pool_map(fn, jobs, workers, log, label, eval_bank):
    out, t0 = [], time.time()
    if workers <= 1:
        if fn is phase1_shard:
            _init_worker(eval_bank)
        for i, j in enumerate(jobs, 1):
            out.append(fn(j))
            log(f"{label} {i}/{len(jobs)} done, {i / max(time.time() - t0, 1e-9):.2f}/s")
        return out
    ctx = mp.get_context("spawn")
    with ctx.Pool(workers, initializer=_init_worker if fn is phase1_shard else None,
                  initargs=(eval_bank,) if fn is phase1_shard else ()) as pool:
        for i, r in enumerate(pool.imap_unordered(fn, jobs), 1):
            out.append(r)
            el = time.time() - t0
            if i == len(jobs) or i % max(1, len(jobs) // 50) == 0:
                eta = el / i * (len(jobs) - i)
                log(f"{label} {i}/{len(jobs)} shards, {i / el:.2f} shards/s, ETA {eta / 60:.1f} min")
    return out


def run(data_dir: str, eval_bank: str, phase: str, workers: int, require_done: bool = True, quiet: bool = False,
        min_train_bytes: dict | None = None) -> dict:
    P = Paths(data_dir, eval_bank)
    log = Log(os.path.join(P.logs, f"process_{phase}.log"), quiet=quiet)
    ready = [s for s in C.ALL_SOURCES if os.path.exists(os.path.join(P.raw, RAW_DIR_OF[s], "DONE"))]
    missing = [s for s in C.ALL_SOURCES if s not in ready]
    if phase == "all" and missing and require_done:
        raise SystemExit(f"STOP: raw sources not DONE yet: {missing}")
    sources = ready if require_done else [s for s in C.ALL_SOURCES if os.path.isdir(os.path.join(P.raw, RAW_DIR_OF[s]))]
    shards = list_shards(P, sources)
    if "openstax" in sources:
        ex = excluded_books(P)
        _atomic_write(os.path.join(P.work, "openstax_excluded_books.json"), json.dumps(ex, indent=1).encode())
        log(f"openstax book gate: excluded {len(ex)} non-English books: " + ", ".join(e["book"] for e in ex))
    log(f"phase1 start: {len(shards)} shards from {sources}")
    res1 = _pool_map(phase1_shard, [(P.data, P.eval_bank, s, p, u) for s, p, u in shards], workers, log, "phase1", eval_bank)
    res1.sort(key=lambda r: r["key"])
    if phase == "phase1":
        return {"phase1": len(res1)}
    # freeze split (step 1) and the cleaning-loss stop
    per_src_val: dict[str, list[str]] = {s: [] for s in sources}
    agg: dict[str, dict] = {}
    for r in res1:
        per_src_val[r["source"]] += r["val_ids"]
        a = agg.setdefault(r["source"], {"n_in": 0, "in_bytes": 0, "n_clean": 0,
                                         "drops": {"too_short": 0, "too_long": 0, "not_english": 0}})
        a["n_in"] += r["n_in"]
        a["in_bytes"] += r["in_bytes"]
        a["n_clean"] += r["n_out"]
        for k, v in r["drops"].items():
            a["drops"][k] += v
    C.freeze_val_ids(P.val, per_src_val)
    log("step1 validation ids frozen: " + ", ".join(f"{s}={len(v)}" for s, v in per_src_val.items()))
    for s, a in agg.items():
        loss = 1 - a["n_clean"] / a["n_in"] if a["n_in"] else 0.0
        a["clean_loss"] = loss
        if loss > CLEAN_LOSS_STOP:
            _atomic_write(os.path.join(P.data, "STOP_REPORT.json"), json.dumps({"stop": "clean_loss", "source": s, **a}, indent=1).encode())
            raise SystemExit(f"STOP: {s} lost {loss:.2%} at cleaning (> 5%): {a['drops']}")
    # phase 2
    p2 = {}
    p2_marker = os.path.join(P.work, "phase2.json")
    if os.path.exists(p2_marker):
        p2 = json.load(open(p2_marker))
    else:
        for kind in (C.PROSE_SOURCES, C.CODE_SOURCES):
            ks = [s for s in kind if s in sources]
            if ks:
                p2["/".join(ks)] = phase2_kind(P, ks, res1, log)
        _atomic_write(p2_marker, json.dumps(p2, sort_keys=True).encode())
    # phase 3
    res3 = _pool_map(phase3_shard, [(P.data, P.eval_bank, r["key"]) for r in res1], workers, log, "phase3", eval_bank)
    res3.sort(key=lambda r: r["key"])
    # phase 4
    res4 = {}
    for s in sources:
        keys = [r["key"] for r in res1 if r["source"] == s]
        for split in ("train", "val"):
            res4[f"{s}/{split}"] = phase4_source_split(P, s, split, keys, log)
    from data.pipeline import report
    return report.write(P, sources, agg, p2, res3, res4, MIN_TRAIN_BYTES if min_train_bytes is None else min_train_bytes, log)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["all", "phase1"])
    ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--data-dir", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    ap.add_argument("--eval-bank", default=None)
    a = ap.parse_args()
    root = os.path.dirname(a.data_dir)
    out = run(a.data_dir, a.eval_bank or os.path.join(root, "eval", "bank.jsonl"), a.phase, a.workers)
    print(json.dumps(out, indent=1)[:4000])
