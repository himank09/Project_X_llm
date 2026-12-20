"""C4: train the final tokenizer and write xtok1 training shards in the approved mix.

  python -m prep.pretokenize --clean data/clean --out data/shards --mix prep/mix_d7.json --drop-filter prep/drop_d27.json
         [--total-tokens 2200000000] [--val-tokens 5000000] [--vocab-size 32768]
         [--tok-sample-mb 200] [--workers 8] [--seed 0] [--allow-shortfall]
         [--stop-after scan|tokenizer|encode]

Input: C1 output, data/clean/<source>/{train,val}/part-NNNNN.jsonl.gz, one JSON
document per line with at least "id" and "text" (contract D1, step 6).

Stages. Work files go in <out>.work/; each stage is resumable and skips finished
parts. A plan.json there pins the settings, and a relaunch with different settings
is refused.
 1. scan       Per part file: every document's selection key and UTF-8 size.
               key = first 8 bytes of sha256("c4:<seed>:<id>"), a fixed random order
               independent of C1's val split hash.
 2. tokenizer  Train BPE on a sample of TRAIN documents only (never val), drawn per
               source in key order, sized by share. Saved as <work>/tokenizer.json.
 3. encode     Per source and split, tokenize documents in key order up to the
               token target, using an estimated bytes/token plus a 10% margin. If the
               estimate falls short, encode further key ranges until the target
               is reached or the source runs out.
 4. write      Per source, take documents in key order until share * total tokens
               (each selected doc repeated `passes` times). Val docs are taken to the
               same shares (no repeats) and shuffled, so any prefix of the val set
               is a mix. Shards go to <out>.tmp/, then an atomic rename to <out>.
               REPORT.json records targets against actuals per source.

Fail-closed: a source short of its target stops the run, unless --allow-shortfall
is given, in which case the shortfall is recorded in the manifest and report.
Duplicate IDs, a missing source, or text that isn't valid UTF-8 stop or are
counted loudly. Nothing is ever silently substituted.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tokenizer.bpe import Tokenizer  # noqa: E402
from train.shards import sha256_file, write_shards  # noqa: E402

U64 = 1 << 64


def doc_key(seed, doc_id):
    return int.from_bytes(hashlib.sha256(f"c4:{seed}:{doc_id}".encode()).digest()[:8], "big")


def read_docs(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                d = json.loads(line)
                yield d["id"], d["text"]


# Document filter (D27): docs in the filter's sources whose text matches its pattern are dropped
# before any selection (scan marks them with size -2), from tokenizer sampling, and from encoding.
NOT_UTF8, DROPPED = -1, -2


def _dropped(path, text, flt):
    if flt is None:
        return False
    pattern, sources = flt
    return Path(path).parent.parent.name in sources and re.search(pattern, text, re.IGNORECASE) is not None


def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ---------- workers (top level so multiprocessing can pickle them) ----------

def _scan_part(args):
    path, seed, flt = args
    keys, sizes = [], []
    for doc_id, text in read_docs(path):
        keys.append(doc_key(seed, doc_id))
        if _dropped(path, text, flt):
            sizes.append(DROPPED)  # D27 filter: never selected, counted
            continue
        try:
            sizes.append(len(text.encode("utf-8")))
        except UnicodeEncodeError:
            sizes.append(NOT_UTF8)  # not valid UTF-8 (lone surrogate): never selected, counted
    return path, np.array(keys, dtype=np.uint64), np.array(sizes, dtype=np.int64)


def _sample_part(args):
    path, seed, threshold, flt = args
    out = []
    for doc_id, text in read_docs(path):
        if doc_key(seed, doc_id) <= threshold and not _dropped(path, text, flt):
            try:
                text.encode("utf-8")
            except UnicodeEncodeError:
                continue
            out.append((doc_id, text))
    return out


_TOK = None


def _init_worker(tok_path):
    global _TOK
    _TOK = Tokenizer.load(tok_path)


def _encode_part(args):
    path, seed, lo, hi, out_bin, flt = args
    keys, lens, ids, toks = [], [], [], []
    bad, roundtrip_checked = 0, False
    for doc_id, text in read_docs(path):
        k = doc_key(seed, doc_id)
        if not (lo < k <= hi) or _dropped(path, text, flt):
            continue
        try:
            t = _TOK.encode(text)
        except UnicodeEncodeError:
            bad += 1
            continue
        if not roundtrip_checked and text:
            if _TOK.decode(t) != text:
                raise RuntimeError(f"tokenizer round-trip failed on {doc_id} in {path}")
            roundtrip_checked = True
        keys.append(k); lens.append(len(t)); ids.append(doc_id); toks.append(np.asarray(t, dtype=np.uint16))
    arr = np.concatenate(toks) if toks else np.zeros(0, dtype=np.uint16)
    tmp = out_bin.with_suffix(".bin.tmp")
    arr.tofile(tmp)
    np.savez(out_bin.with_suffix(".tmp.npz"), keys=np.array(keys, dtype=np.uint64),
             lens=np.array(lens, dtype=np.int64))
    (out_bin.with_suffix(".ids.tmp")).write_text("\n".join(ids))
    os.replace(tmp, out_bin)
    os.replace(out_bin.with_suffix(".tmp.npz"), out_bin.with_suffix(".npz"))
    os.replace(out_bin.with_suffix(".ids.tmp"), out_bin.with_suffix(".ids"))
    out_bin.with_suffix(".done").write_text("ok\n")
    return str(out_bin), int(arr.size), bad


# ---------- pipeline ----------

def fresh_staging(tmp):
    """Create an empty staging dir. A leftover one is removed only if it carries our marker file
    (so a user directory that happens to share the name is never deleted)."""
    tmp = Path(tmp)
    if tmp.exists():
        if not (tmp / ".rook_staging").exists():
            raise SystemExit(f"FAIL: {tmp} exists but wasn't created by this tool (no .rook_staging marker); move it aside")
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    (tmp / ".rook_staging").write_text("staging directory; safe to delete\n")
    return tmp


DEFAULT_EVAL_BANK = Path(__file__).resolve().parent.parent / "eval" / "bank.jsonl"


class C4:
    def __init__(self, a):
        self.a = a
        self.clean, self.out = Path(a.clean), Path(a.out)
        self.work = Path(str(self.out) + ".work")
        mix = json.loads(Path(a.mix).read_text())["sources"]
        tot = sum(v["share"] for v in mix.values())
        if abs(tot - 1.0) > 1e-9:
            raise SystemExit(f"FAIL: mix shares sum to {tot}, not 1")
        self.mix = mix
        # Eval bank pin (CCR finding): C1 removed training text overlapping this bank. If the bank
        # changes afterwards, that protection is stale, so its hash is pinned in plan.json and the
        # shard manifest, and checked against C1's manifest when C1 recorded one.
        self.bank_file = Path(getattr(a, "eval_bank", None) or DEFAULT_EVAL_BANK)
        self.bank_sha = hashlib.sha256(self.bank_file.read_bytes()).hexdigest()
        c1 = self.clean.parent / "MANIFEST.json"
        c1_sha = json.loads(c1.read_text()).get("eval_bank_sha256") if c1.exists() else None
        if c1_sha is None:
            msg = (f"{c1} records no eval_bank_sha256, so it can't be confirmed that C1 decontaminated "
                   f"against this eval bank ({self.bank_sha[:16]}…)")
            if not getattr(a, "allow_unpinned_bank", False):  # fail closed (CCR round 2)
                raise SystemExit(f"FAIL: {msg}; pass --allow-unpinned-bank only for test data")
            log(f"WARNING: {msg} (--allow-unpinned-bank)")
        elif c1_sha != self.bank_sha:
            raise SystemExit(f"FAIL: eval bank {self.bank_file} (sha {self.bank_sha[:16]}…) differs from the one C1 "
                             f"decontaminated against ({c1_sha[:16]}…); rerun C1's decontamination first")
        self.filter, self.flt = None, None
        if getattr(a, "drop_filter", None):
            f = json.loads(Path(a.drop_filter).read_text())
            bad = set(f["sources"]) - set(mix)
            if bad or not f["sources"] or not f["pattern"] or f.get("flags", "IGNORECASE") != "IGNORECASE":
                raise SystemExit(f"FAIL: drop filter {a.drop_filter}: sources must be a non-empty subset of the mix "
                                 f"(unknown: {sorted(bad)}), pattern non-empty, flags IGNORECASE")
            re.compile(f["pattern"])
            self.filter = {"name": f["name"], "sources": sorted(f["sources"]), "pattern": f["pattern"], "flags": "IGNORECASE",
                           "file_sha256": hashlib.sha256(Path(a.drop_filter).read_bytes()).hexdigest()}
            self.flt = (f["pattern"], tuple(sorted(f["sources"])))
            log(f"drop filter {f['name']}: sources {self.filter['sources']}")
        self.parts = {}
        for s in mix:
            for split in ("train", "val"):
                ps = sorted((self.clean / s / split).glob("part-*.jsonl.gz"))
                if not ps:
                    raise SystemExit(f"FAIL: no input parts for {s}/{split} under {self.clean}")
                self.parts[(s, split)] = ps
        self.ctx = get_context("spawn")

    def plan(self):
        p = {k: getattr(self.a, k) for k in ("total_tokens", "val_tokens", "vocab_size", "tok_sample_mb", "seed")}
        p["mix"] = self.mix
        p["eval_bank_sha256"] = self.bank_sha
        p["doc_filter"] = self.filter
        # size and mtime of every input part: if C1 rewrites a part (e.g. a scrub rerun), cached
        # stages from the old text are refused instead of silently reused (CCR finding, 2026-12-20).
        p["inputs"] = {f"{s}/{sp}": [[x.name, x.stat().st_size, x.stat().st_mtime_ns] for x in ps]
                       for (s, sp), ps in self.parts.items()}
        self.work.mkdir(parents=True, exist_ok=True)
        f = self.work / "plan.json"
        if f.exists():
            old = json.loads(f.read_text())
            if old != p:
                raise SystemExit(f"FAIL: {f} was made with different settings or inputs; "
                                 f"use a fresh --out or delete {self.work}")
        else:
            f.write_text(json.dumps(p, indent=2))

    # 1. scan
    def scan(self):
        f = self.work / "scan.npz"
        if f.exists():
            z = np.load(f, allow_pickle=False)
            self.scan_data = {tuple(k.split("|")): (z[k + "|keys"], z[k + "|sizes"]) for k in json.loads(z["names"].item())}
            log("scan: reused")
            return
        jobs = [(str(p), self.a.seed, self.flt) for ps in self.parts.values() for p in ps]
        t0, res = time.time(), {}
        with self.ctx.Pool(self.a.workers) as pool:
            for i, r in enumerate(pool.imap_unordered(_scan_part, jobs), 1):
                res[r[0]] = r
                el = time.time() - t0
                log(f"scan: part {i}/{len(jobs)} ({el:.0f}s, ETA {el / i * (len(jobs) - i):.0f}s)")
        self.scan_data, arrays = {}, {}
        for (s, split), ps in self.parts.items():
            keys = np.concatenate([res[str(p)][1] for p in ps])
            sizes = np.concatenate([res[str(p)][2] for p in ps])
            self.scan_data[(s, split)] = (keys, sizes)
            arrays[f"{s}|{split}|keys"], arrays[f"{s}|{split}|sizes"] = keys, sizes
        allk = np.concatenate([k for k, _ in self.scan_data.values()])
        u, c = np.unique(allk, return_counts=True)
        if (c > 1).any():  # the key is a hash of the id, so equal keys mean equal ids
            raise SystemExit(f"FAIL: {int((c > 1).sum())} duplicate document ids across the inputs")
        names = json.dumps([f"{s}|{sp}" for s, sp in self.scan_data])
        np.savez(self.work / "scan.tmp.npz", names=np.array(names), **arrays)
        os.replace(self.work / "scan.tmp.npz", f)

    def key_threshold(self, s, split, byte_budget, above=0):
        """Smallest key such that docs with key in (above, key] hold >= byte_budget bytes."""
        keys, sizes = self.scan_data[(s, split)]
        m = (keys > np.uint64(above)) & (sizes >= 0)
        k, z = keys[m], sizes[m]
        order = np.argsort(k, kind="stable")
        cum = np.cumsum(z[order])
        if len(cum) == 0:
            return above, 0
        i = int(np.searchsorted(cum, byte_budget))
        if i >= len(cum):
            return U64 - 1, int(cum[-1])
        return int(k[order][i]), int(cum[i])

    # 2. tokenizer
    def tokenizer(self):
        path = self.work / "tokenizer.json"
        if path.exists():
            self.tok = Tokenizer.load(str(path))
            log(f"tokenizer: reused (vocab {self.tok.vocab_size})")
            return
        budget = self.a.tok_sample_mb * 1e6
        jobs, self.tok_sample = [], {}
        for s, v in self.mix.items():
            thr, _ = self.key_threshold(s, "train", budget * v["share"])
            jobs += [(str(p), self.a.seed, thr, self.flt) for p in self.parts[(s, "train")]]
        t0 = time.time()
        with self.ctx.Pool(self.a.workers) as pool:
            got = [d for r in pool.map(_sample_part, jobs) for d in r]
        texts = [t for _, t in got]
        self.tok_sample_ids = [i for i, _ in got]
        mb = sum(len(t.encode()) for t in texts) / 1e6
        log(f"tokenizer: training on {len(texts)} train docs, {mb:.1f} MB (read {time.time() - t0:.0f}s)")
        t0 = time.time()
        tok = Tokenizer.train(texts, vocab_size=self.a.vocab_size)
        if tok.vocab_size != self.a.vocab_size:
            raise SystemExit(f"FAIL: tokenizer reached vocab {tok.vocab_size}, asked for {self.a.vocab_size}")
        tok.save(str(self.work / "tokenizer.tmp.json"))
        os.replace(self.work / "tokenizer.tmp.json", path)
        (self.work / "tokenizer_stats.json").write_text(json.dumps(
            {"sample_docs": len(texts), "sample_mb": round(mb, 2), "train_s": round(time.time() - t0, 1)}))
        self.tok = tok
        log(f"tokenizer: vocab {tok.vocab_size} in {time.time() - t0:.1f}s")

    def targets(self):
        t = {}
        for s, v in self.mix.items():
            t[(s, "train")] = int(round(self.a.total_tokens * v["share"] / v["passes"]))  # unique tokens
            t[(s, "val")] = int(round(self.a.val_tokens * v["share"]))
        return t

    # 3. encode
    def encode(self):
        tok_path = str(self.work / "tokenizer.json")
        targets, t0 = self.targets(), time.time()
        self.encoded, self.bad_utf8 = {}, {}
        bpt = 3.44  # first-round bytes/token guess (C2, measured); refined per source after round 0
        with self.ctx.Pool(self.a.workers, initializer=_init_worker, initargs=(tok_path,)) as pool:
            for (s, split), target in targets.items():
                lo, rnd, have, files = 0, 0, 0, []
                est = bpt
                while have < target and lo < U64 - 1:
                    hi, nbytes = self.key_threshold(s, split, (target - have) * est * 1.10, above=lo)
                    if hi <= lo:
                        break
                    d = self.work / "enc" / s / split / f"r{rnd}"
                    d.mkdir(parents=True, exist_ok=True)
                    jobs = []
                    for p in self.parts[(s, split)]:
                        ob = d / (p.name.replace(".jsonl.gz", "") + ".bin")
                        files.append(ob)
                        if not ob.with_suffix(".done").exists():
                            jobs.append((str(p), self.a.seed, lo, hi, ob, self.flt))
                    for _, n, bad in pool.imap_unordered(_encode_part, jobs):
                        self.bad_utf8[s] = self.bad_utf8.get(s, 0) + bad
                    got = sum(int(np.load(f.with_suffix(".npz"))["lens"].sum()) for f in files[-len(self.parts[(s, split)]):])
                    if got:
                        est = nbytes / got if rnd == 0 else est
                    have += got
                    log(f"encode {s}/{split} round {rnd}: {have:,}/{target:,} tokens "
                        f"({nbytes / max(got, 1):.2f} B/tok) elapsed {time.time() - t0:.0f}s")
                    lo, rnd = hi, rnd + 1
                self.encoded[(s, split)] = files

    def _select(self, s, split, target):
        """Docs in key order until target tokens (each counted with its EOS)."""
        recs = []
        for f in self.encoded[(s, split)]:
            z = np.load(f.with_suffix(".npz"))
            offs = np.concatenate([[0], np.cumsum(z["lens"])[:-1]]) if len(z["lens"]) else np.zeros(0, np.int64)
            ids = f.with_suffix(".ids").read_text().split("\n") if z["lens"].size else []
            for k, off, ln, i in zip(z["keys"], offs, z["lens"], ids):
                recs.append((int(k), str(f), int(off), int(ln), i))
        recs.sort()
        out, n = [], 0
        for r in recs:
            if n >= target:
                break
            out.append(r)
            n += r[3] + 1
        return out, n

    # 4. write
    def write(self):
        if self.out.exists():  # checked first too, so a pre-existing output doesn't waste the whole write
            raise SystemExit(f"FAIL: {self.out} already exists; refusing to overwrite (move it aside first)")
        targets, report, short = self.targets(), {"sources": {}}, []
        sel = {}
        for (s, split), target in targets.items():
            docs, n = self._select(s, split, target)
            keys, sizes = self.scan_data[(s, split)]
            sel[(s, split)] = docs
            passes = self.mix[s]["passes"] if split == "train" else 1
            r = report["sources"].setdefault(s, {})
            r[split] = {"target_tokens": target * passes, "actual_tokens": n * passes, "unique_tokens": n,
                        "passes": passes, "docs_selected": len(docs), "docs_available": int((sizes >= 0).sum()),
                        "bytes_available": int(sizes[sizes >= 0].sum()), "docs_not_utf8": int((sizes == NOT_UTF8).sum()),
                        "docs_dropped_filter": int((sizes == DROPPED).sum())}
            sel_keys = np.array([d[0] for d in docs], dtype=np.uint64)
            n_no_eos = n - len(docs)
            r[split]["bytes_per_token"] = round(float(sizes[np.isin(keys, sel_keys)].sum()) / n_no_eos, 3) if n_no_eos else None
            if n < target:
                short.append(f"{s}/{split}: {n:,} of {target:,} unique tokens")
        if short and not self.a.allow_shortfall:
            raise SystemExit("FAIL: sources short of target (rerun with --allow-shortfall to accept, "
                             "which is recorded): " + "; ".join(short))
        if short:
            log("WARNING: accepted shortfall: " + "; ".join(short))
        train_ids = {d[4] for (s, sp), v in sel.items() if sp == "train" for d in v}
        val_ids = {d[4] for (s, sp), v in sel.items() if sp == "val" for d in v}
        if train_ids & val_ids:
            raise SystemExit(f"FAIL: {len(train_ids & val_ids)} documents in both train and val")

        maps = {}

        def tokens(rec):
            _, f, off, ln, _ = rec
            if f not in maps:
                maps[f] = np.memmap(f, dtype=np.uint16, mode="r")
            return maps[f][off:off + ln]

        def train_docs():
            for s in self.mix:
                for _ in range(self.mix[s]["passes"]):
                    for rec in sel[(s, "train")]:
                        yield tokens(rec)

        val_recs = [r for s in self.mix for r in sel[(s, "val")]]
        val_src = [k for k, s in enumerate(self.mix) for _ in sel[(s, "val")]]
        perm = np.random.default_rng([self.a.seed, 7]).permutation(len(val_recs))
        # Per-source validation loss and bits per byte (CCR M8, M10): each val document's source and
        # length (with its <|eos|>), in write order, plus each source's val bytes per token.
        val_docs_meta = [[val_src[i], val_recs[i][3] + 1] for i in perm]

        def val_docs():
            for i in perm:
                yield tokens(val_recs[i])

        tmp = fresh_staging(Path(str(self.out) + ".tmp"))
        shutil.copy(self.work / "tokenizer.json", tmp / "tokenizer.json")
        stats = json.loads((self.work / "tokenizer_stats.json").read_text()) if (self.work / "tokenizer_stats.json").exists() else None
        report["tokenizer"] = {"sha256": sha256_file(tmp / "tokenizer.json"), "vocab_size": self.tok.vocab_size, **(stats or {})}
        report["shortfall_accepted"] = short
        report["doc_filter"] = self.filter
        report["seed"] = self.a.seed
        eos = self.tok.special_id("<|eos|>")
        # Where each source (and each repeat pass) sits in the concatenated train stream,
        # in train-shard manifest order. Used by the poisoning scan (S1-B) and audits.
        spans, pos = [], 0
        for s in self.mix:
            n = sum(r[3] + 1 for r in sel[(s, "train")])
            for ps in range(self.mix[s]["passes"]):
                spans.append({"source": s, "pass": ps, "start": pos, "end": pos + n})
                pos += n
        write_shards(tmp, {"train": train_docs(), "val": val_docs()}, vocab_size=self.tok.vocab_size, eos_id=eos,
                     extra={"producer": "C4 prep/pretokenize.py", "tokenizer_file": "tokenizer.json",
                            "train_spans": spans,
                            "tokenizer_sha256": report["tokenizer"]["sha256"], "mix": self.mix,
                            "seed": self.a.seed, "shortfall_accepted": short, "eval_bank_sha256": self.bank_sha,
                            "doc_filter": self.filter,
                            "val_sources": list(self.mix), "val_docs": val_docs_meta,
                            "val_bytes_per_token": {s: report["sources"][s]["val"]["bytes_per_token"] for s in self.mix}})
        tot = sum(r["train"]["actual_tokens"] for r in report["sources"].values())
        for r in report["sources"].values():
            r["train"]["share_actual"] = round(r["train"]["actual_tokens"] / tot, 4)
        report["train_tokens_total"] = tot
        (tmp / "REPORT.json").write_text(json.dumps(report, indent=2))
        if self.out.exists():
            raise SystemExit(f"FAIL: {self.out} already exists; refusing to overwrite (move it aside first)")
        (tmp / ".rook_staging").unlink()
        os.replace(tmp, self.out)
        log(f"write: {tot:,} train tokens -> {self.out}")
        return report


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mix", required=True)
    ap.add_argument("--total-tokens", type=int, default=2_200_000_000)
    ap.add_argument("--val-tokens", type=int, default=5_000_000)
    ap.add_argument("--vocab-size", type=int, default=32768)
    ap.add_argument("--tok-sample-mb", type=float, default=200)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--allow-shortfall", action="store_true")
    ap.add_argument("--drop-filter", help="JSON file {name, sources, pattern}: drop matching docs of those sources (D27)")
    ap.add_argument("--stop-after", choices=["scan", "tokenizer", "encode"])
    ap.add_argument("--eval-bank", default=str(DEFAULT_EVAL_BANK),
                    help="the eval bank C1 decontaminated against; its SHA-256 is pinned")
    ap.add_argument("--allow-unpinned-bank", action="store_true", help="test data only: C1 manifest without a bank hash")
    a = ap.parse_args(argv)
    if a.stop_after is None and Path(a.out).exists():  # before hours of scan/encode work (CCR round 2)
        raise SystemExit(f"FAIL: {a.out} already exists; refusing to overwrite (move it aside first)")
    c = C4(a)
    c.plan()
    c.scan()
    if a.stop_after == "scan":
        return None
    c.tokenizer()
    if a.stop_after == "tokenizer":
        return None
    c.encode()
    if a.stop_after == "encode":
        return None
    return c.write()


if __name__ == "__main__":
    main()
