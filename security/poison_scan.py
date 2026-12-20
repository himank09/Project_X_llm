"""S1-B poisoning scan over the C4 training shards (exactly the tokens the model will see).

  python -m security.poison_scan --shards data/shards --out reports/poison_scan
         [--n 13] [--min-docs 20] [--top 200] [--chunk-tokens 50000000] [--sketch-log2 28]

What it reports (observations for human review, never a verdict):
 1. Repeated passages: token 13-grams that occur in >= min_docs distinct documents,
    with exact document counts, the sources they appear in, and decoded text.
    Overlapping 13-grams from one longer passage are merged into a single entry.
 2. Per-document anomalies:
    - repetition: 1 - (distinct 13-grams / total 13-grams), for documents with >= 50 13-grams;
    - rare characters: the share of tokens 128-255, which are UTF-8 fragments of
      characters the tokenizer never merged (unusual scripts, obfuscation, junk).
    Per source: p50, p99, and max, plus the top 50 documents for each.

Only the first pass of each source is scanned (C4's train_spans), so planned
repeats such as OpenStax's 2 passes don't count as cross-document repetition.

Method: a 64-bit hash for every 13-gram that doesn't cross a document boundary.
Pass 1 counts (13-gram, document) pairs in a count sketch, which only ever
overcounts, so nothing can be missed. Pass 2 keeps only 13-grams whose sketch
count reaches min_docs and counts their documents exactly. Shards are hash-checked
on open (train/shards.py).
"""

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from train.shards import manifest_sha256, open_shards  # noqa: E402

M1 = np.uint64(0xBF58476D1CE4E5B9)
M2 = np.uint64(0x94D049BB133111EB)
PRIME = np.uint64(0x9E3779B97F4A7C15)
DOCMIX = np.uint64(0xD6E8FEB86659FD93)


def mix64(x):
    with np.errstate(over="ignore"):
        x = x ^ (x >> np.uint64(30)); x = x * M1
        x = x ^ (x >> np.uint64(27)); x = x * M2
        return x ^ (x >> np.uint64(31))


def ngram_hashes(tok, n):
    m = len(tok) - n + 1
    if m <= 0:
        return np.zeros(0, np.uint64)
    t = tok.astype(np.uint64) + np.uint64(1)
    h = np.zeros(m, np.uint64)
    with np.errstate(over="ignore"):
        for j in range(n):
            h = h * PRIME + t[j:j + m]
    return mix64(h)


BANDS = (("20-99 documents", 20, 99), ("100-999 documents", 100, 999), ("1,000+ documents", 1000, 1 << 62))


class Scanner:
    def __init__(self, shard_dir, n=13, min_docs=20, chunk_tokens=50_000_000, sketch_log2=28):
        self.dir = Path(shard_dir)
        self.man, self.maps = open_shards(self.dir, "train")
        self.n, self.min_docs, self.chunk = n, min_docs, chunk_tokens
        self.eos = self.man["eos_id"]
        self.sketch = np.zeros(1 << sketch_log2, np.uint32)
        self.smask = np.uint64((1 << sketch_log2) - 1)
        offs = np.cumsum([0] + [len(m) for m in self.maps])
        total = int(offs[-1])
        spans = self.man.get("train_spans")
        if not spans:
            print("WARNING: manifest has no train_spans; treating all shards as one first-pass source, so "
                  "repeat passes (OpenStax) would count as cross-document repetition", file=sys.stderr, flush=True)
            spans = [{"source": "unknown", "pass": 0, "start": 0, "end": total}]
        if spans[-1]["end"] != total:
            raise SystemExit(f"FAIL: train_spans end at {spans[-1]['end']}, shards hold {total} tokens")
        self.sources = sorted({s["source"] for s in spans})
        # Segments: first-pass spans cut at shard boundaries -> (shard, local start, local end, source idx)
        self.segments = []
        for s in spans:
            if s["pass"] != 0:
                continue
            for i, m in enumerate(self.maps):
                a, b = max(s["start"], int(offs[i])), min(s["end"], int(offs[i + 1]))
                if a < b:
                    self.segments.append((i, a - int(offs[i]), b - int(offs[i]), self.sources.index(s["source"]), a))
        self.tokens_scanned = sum(b - a for _, a, b, _, _ in self.segments)

    def _per_chunk(self, tok):
        n, eos = self.n, self.eos
        is_eos = tok == eos
        ends = np.flatnonzero(is_eos)
        starts = np.r_[0, ends[:-1] + 1]
        doc_of = np.cumsum(is_eos) - is_eos  # doc index (within chunk) of each token
        h = ngram_hashes(tok, n)
        c = np.r_[0, np.cumsum(is_eos)]
        valid = (c[n:n + len(h)] - c[:len(h)]) == 0  # window holds no EOS
        idx = np.flatnonzero(valid)
        return h[idx], doc_of[idx], idx, starts, ends, doc_of

    def run(self, log=print):
        t0 = time.time()
        n_docs, doc_src, doc_start, doc_len, rep, rare = 0, [], [], [], [], []
        done = 0
        # Pass 1: sketch of (13-gram, doc) pairs plus per-doc anomaly metrics.
        for tok, g, src in self._chunks_with_global():
            hv, dv, _, starts, ends, doc_of = self._per_chunk(tok)
            nd = len(ends)
            key = mix64(hv ^ ((dv.astype(np.uint64) + np.uint64(1)) * DOCMIX))
            _, first = np.unique(key, return_index=True)
            hu, du = hv[first], dv[first]
            np.add.at(self.sketch, (hu & self.smask).astype(np.int64), 1)
            tot = np.bincount(dv, minlength=nd)
            uni = np.bincount(du, minlength=nd)
            r = np.where(tot >= 50, 1.0 - uni / np.maximum(tot, 1), np.nan)
            lens = ends - starts
            rb = np.bincount(doc_of, weights=((tok >= 128) & (tok < 256)).astype(np.float64), minlength=nd)
            rare.append(np.where(lens > 0, rb / np.maximum(lens, 1), 0.0)); rep.append(r)
            doc_src.append(np.full(nd, src, np.int16)); doc_start.append(g + starts); doc_len.append(lens)
            n_docs += nd
            done += len(tok)
            el = time.time() - t0
            log(f"pass 1: {done:,}/{self.tokens_scanned:,} tokens ({100 * done / self.tokens_scanned:.1f}%), "
                f"{el:.0f}s, ETA {el / done * (self.tokens_scanned - done):.0f}s")
        self.doc_src, self.doc_start = np.concatenate(doc_src), np.concatenate(doc_start)
        self.doc_len, self.rep, self.rare = np.concatenate(doc_len), np.concatenate(rep), np.concatenate(rare)

        # Pass 2: exact distinct-doc counts for sketch candidates.
        H, D, POS, base, done, t1 = [], [], [], 0, 0, time.time()
        for tok, g, src in self._chunks_with_global():
            hv, dv, idx, starts, ends, _ = self._per_chunk(tok)
            key = mix64(hv ^ ((dv.astype(np.uint64) + np.uint64(1)) * DOCMIX))
            _, first = np.unique(key, return_index=True)
            hu, du, pu = hv[first], dv[first], idx[first]
            cand = self.sketch[(hu & self.smask).astype(np.int64)] >= self.min_docs
            H.append(hu[cand]); D.append(du[cand] + base); POS.append(g + pu[cand])
            base += len(ends)
            done += len(tok)
            el = time.time() - t1
            log(f"pass 2: {done:,}/{self.tokens_scanned:,} tokens, {el:.0f}s, ETA {el / done * (self.tokens_scanned - done):.0f}s")
        H, D, POS = np.concatenate(H), np.concatenate(D), np.concatenate(POS)
        order = np.argsort(H, kind="stable")
        H, D, POS = H[order], D[order], POS[order]
        uh, first, counts = np.unique(H, return_index=True, return_counts=True)
        keep = counts >= self.min_docs
        self.rep_hashes = uh[keep]
        self.rep_counts = counts[keep]
        self.rep_first = first[keep]
        self._H, self._D, self._POS = H, D, POS
        self.elapsed = time.time() - t0
        return self

    def _chunks_with_global(self):
        for si, a, b, src, g0 in self.segments:
            m = self.maps[si]
            seg_a = a
            while a < b:
                e = min(b, a + self.chunk)
                if e < b:
                    nxt = np.flatnonzero(np.asarray(m[e - 1:b]) == self.eos)
                    if len(nxt) == 0:
                        raise SystemExit(f"FAIL: no EOS between {e} and {b} in shard {si}")
                    e = e - 1 + int(nxt[0]) + 1
                tok = np.asarray(m[a:e])
                if tok[-1] != self.eos:
                    raise SystemExit(f"FAIL: segment in shard {si} does not end with EOS")
                yield tok, g0 + (a - seg_a), src
                a = e

    # ---------- report ----------
    def _global_tokens(self, start, end):
        offs = np.cumsum([0] + [len(m) for m in self.maps])
        i = int(np.searchsorted(offs, start, side="right") - 1)
        return np.asarray(self.maps[i][start - int(offs[i]):end - int(offs[i])])

    def passages(self):
        """Merge overlapping repeated n-grams into passages. Returns all of them, by document count."""
        if len(self.rep_hashes) == 0:
            return []
        info = {}
        for h, f, c in zip(self.rep_hashes.tolist(), self.rep_first.tolist(), self.rep_counts.tolist()):
            sl = slice(f, f + c)  # only the repeated hashes: no per-candidate arrays (CCR finding)
            info[h] = (c, int(self._POS[sl].min()), self._D[sl])
        items = sorted(info.items(), key=lambda kv: kv[1][1])  # by first position
        merged, cur = [], None
        for h, (cnt, pos, docs) in items:
            if cur and pos == cur["end_pos"] + 1 and cnt == cur["count"]:
                cur["end_pos"] = pos
                continue
            cur = {"count": cnt, "start_pos": pos, "end_pos": pos, "docs": docs}
            merged.append(cur)
        merged.sort(key=lambda m: (-m["count"], m["start_pos"]))
        out = []
        for m in merged:
            length = m["end_pos"] - m["start_pos"] + self.n
            srcs = np.bincount(self.doc_src[m["docs"]], minlength=len(self.sources))
            out.append({"doc_count": int(m["count"]), "length_tokens": int(length),
                        "sources": {self.sources[i]: int(c) for i, c in enumerate(srcs) if c},
                        "first_global_pos": int(m["start_pos"]),
                        "tokens": self._global_tokens(m["start_pos"], m["start_pos"] + length).tolist()})
        return out

    def report(self, top=200, tokenizer=None, allowlist=()):
        """Review view: passages split into document-count bands, each with its own top list, so a
        rarely repeated passage (a planted trigger in a few dozen documents) can't be crowded out by
        boilerplate repeated in thousands. Passages that contain an allowlist string (known
        boilerplate) are counted but left out of the view. All passages go to all_passages."""
        dec = (lambda ids: tokenizer.decode(list(ids))) if tokenizer else (lambda ids: str(list(ids)))
        P = self.passages()
        for p in P:
            p["text"] = dec(p.pop("tokens"))
        # A passage is hidden only if it lies wholly inside an allowlisted string. Hiding any passage that
        # merely CONTAINS one would let a trigger planted right after known boilerplate disappear (CCR round 2).
        is_allowed = lambda p: any(p["text"].strip() in a for a in allowlist)
        allowed = [p for p in P if is_allowed(p)]
        view = [p for p in P if not is_allowed(p)]
        bands = {}
        for k, (name, lo, hi) in enumerate(BANDS):
            if k == 0:  # the lowest band starts at min_docs, so nothing repeated falls between bands
                lo, name = self.min_docs, f"{self.min_docs}-{hi} documents"
            inb = [p for p in view if lo <= p["doc_count"] <= hi]
            bands[name] = {"passages": len(inb), "top": inb[:top]}

        def dist(v):
            v = v[~np.isnan(v)]
            if len(v) == 0:
                return None
            return {"p50": round(float(np.percentile(v, 50)), 4), "p99": round(float(np.percentile(v, 99)), 4),
                    "max": round(float(v.max()), 4), "n": int(len(v))}

        per_source = {}
        for i, s in enumerate(self.sources):
            m = self.doc_src == i
            per_source[s] = {"docs": int(m.sum()), "repetition": dist(self.rep[m]), "rare_char_rate": dist(self.rare[m])}

        def top_docs(metric, k=50):
            v = np.nan_to_num(metric, nan=-1.0)
            order = np.argsort(-v, kind="stable")[:k]
            res = []
            for d in order:
                if v[d] < 0:
                    break
                s0 = int(self.doc_start[d])
                res.append({"value": round(float(v[d]), 4), "source": self.sources[self.doc_src[d]],
                            "doc_global_start": s0, "doc_tokens": int(self.doc_len[d]),
                            "snippet": dec(self._global_tokens(s0, s0 + min(80, int(self.doc_len[d]))))})
            return res

        return {"shards": str(self.dir), "manifest_sha256": manifest_sha256(self.dir),
                "n": self.n, "min_docs": self.min_docs, "tokens_scanned": int(self.tokens_scanned),
                "docs_scanned": int(len(self.doc_src)), "elapsed_s": round(self.elapsed, 1),
                "repeated_ngrams": int(len(self.rep_hashes)), "per_source": per_source,
                "passages_total": len(P), "allowlisted": {"passages": len(allowed), "entries": list(allowlist)},
                "bands": bands, "all_passages": P,
                "top_repetitive_docs": top_docs(self.rep), "top_rare_char_docs": top_docs(self.rare)}


def to_markdown(r):
    L = [f"# Poisoning scan (S1-B)\n", f"- Shards: `{r['shards']}` (manifest SHA-256 `{r['manifest_sha256'][:16]}…`)",
         f"- Scanned {r['tokens_scanned']:,} tokens in {r['docs_scanned']:,} documents (first pass of each source), {r['elapsed_s']} s.",
         f"- {r['repeated_ngrams']:,} distinct {r['n']}-grams occur in at least {r['min_docs']} documents.",
         "- These are observations for review, not a verdict.\n", "## Per source\n",
         "| Source | Docs | Repetition p50 / p99 / max | Rare-char rate p50 / p99 / max |", "|---|---|---|---|"]
    f = lambda d: "n/a" if not d else f"{d['p50']} / {d['p99']} / {d['max']}"
    for s, v in r["per_source"].items():
        L.append(f"| {s} | {v['docs']:,} | {f(v['repetition'])} | {f(v['rare_char_rate'])} |")
    L += [f"\n## Repeated passages by band\n",
          f"{r['passages_total']:,} passages in total; {r['allowlisted']['passages']:,} match the boilerplate allowlist and are left "
          f"out below (the full list is in the JSON). Review every band: a planted trigger is most likely in the lowest one."]
    for name, b in r["bands"].items():
        L += [f"\n### {name} ({b['passages']:,} passages, top {len(b['top'])} shown)\n", "| Docs | Tokens | Sources | Text |", "|---|---|---|---|"]
        for p in b["top"]:
            t = p["text"].replace("\n", "⏎").replace("|", "\\|")[:200]
            L.append(f"| {p['doc_count']:,} | {p['length_tokens']} | {', '.join(f'{k} {v}' for k, v in p['sources'].items())} | {t} |")
    for title, key in (("Most repetitive documents", "top_repetitive_docs"), ("Highest rare-character rate", "top_rare_char_docs")):
        L += [f"\n## {title}\n", "| Value | Source | Tokens | Start | Snippet |", "|---|---|---|---|---|"]
        for d in r[key]:
            t = d["snippet"].replace("\n", "⏎").replace("|", "\\|")[:160]
            L.append(f"| {d['value']} | {d['source']} | {d['doc_tokens']:,} | {d['doc_global_start']:,} | {t} |")
    return "\n".join(L) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--shards", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--n", type=int, default=13)
    ap.add_argument("--min-docs", type=int, default=20)
    ap.add_argument("--top", type=int, default=200)
    ap.add_argument("--chunk-tokens", type=int, default=50_000_000)
    ap.add_argument("--sketch-log2", type=int, default=28)
    ap.add_argument("--allowlist", help="file of known-boilerplate strings, one per line; matching passages are counted, not shown")
    a = ap.parse_args(argv)
    sc = Scanner(a.shards, a.n, a.min_docs, a.chunk_tokens, a.sketch_log2).run(
        log=lambda m: print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True))
    tok = None
    tf = sc.man.get("tokenizer_file")
    if tf:
        from tokenizer.bpe import Tokenizer
        tok = Tokenizer.load(str(Path(a.shards) / tf))
    allow = [l for l in Path(a.allowlist).read_text().splitlines() if l.strip()] if a.allowlist else []
    r = sc.report(a.top, tok, allow)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "poison_scan.json").write_text(json.dumps(r, indent=2))
    (out / "poison_scan.md").write_text(to_markdown(r))
    print(f"wrote {out}/poison_scan.json and poison_scan.md", flush=True)
    return r


if __name__ == "__main__":
    main()
