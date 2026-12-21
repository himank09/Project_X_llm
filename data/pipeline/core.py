"""Pure, testable building blocks for C1 Part B (contract D1, steps 1-6).

Hashing note: token hashes use Python's built-in str hash, which is only stable across
processes when PYTHONHASHSEED is fixed. `require_hashseed()` enforces PYTHONHASHSEED=0;
run.py re-executes itself with it set, and the tests do the same.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import re
import string
import unicodedata

import numpy as np

# ---------------------------------------------------------------- sources

PROSE_SOURCES = ("fineweb_edu", "cosmopedia_v2", "finemath", "wikipedia", "openstax")
CODE_SOURCES = ("stack_edu",)
ALL_SOURCES = PROSE_SOURCES + CODE_SOURCES

SOURCE_LICENSE = {
    "fineweb_edu": ("ODC-By 1.0 + Common Crawl terms of use",
                    "FineWeb-Edu (HuggingFaceFW/fineweb-edu), ODC-By 1.0; derived from Common Crawl."),
    "cosmopedia_v2": ("ODC-By", "Cosmopedia v2 from SmolLM-Corpus (HuggingFaceTB/smollm-corpus), ODC-By."),
    "finemath": ("ODC-By 1.0 + Common Crawl terms of use",
                 "FineMath-4+ (HuggingFaceTB/finemath), ODC-By 1.0; derived from Common Crawl."),
    "wikipedia": ("CC BY-SA 3.0 and GFDL", "Wikipedia (wikimedia/wikipedia 20231101.en), CC BY-SA 3.0 / GFDL."),
    "openstax": ("per book (see meta.license)",
                 "OpenStax textbooks (openstax.org) via crumb/openstax-text; per-book licenses from the OpenStax catalog."),
    "stack_edu": ("per file (permissive only) + The Stack v2 terms of use",
                  "Stack-Edu Python (HuggingFaceTB/stack-edu) file IDs; content from Software Heritage; The Stack v2 terms."),
}


def require_hashseed() -> None:
    if os.environ.get("PYTHONHASHSEED") != "0":
        raise RuntimeError("PYTHONHASHSEED must be 0 for deterministic token hashing (run via data/pipeline/run.py)")


# ---------------------------------------------------------------- step 1: split

def is_val(doc_id: str) -> bool:
    """D1 step 1: validation when int(sha256(id)[:8], 16) % 100 == 0 (about 1%)."""
    return int(hashlib.sha256(doc_id.encode("utf-8")).hexdigest()[:8], 16) % 100 == 0


def freeze_val_ids(val_dir: str, per_source: dict[str, list[str]]) -> None:
    """Write data/val_ids/<source>.txt (sorted) and SHA256SUMS. Never overwrite different contents."""
    os.makedirs(val_dir, exist_ok=True)
    new = {f"{s}.txt": ("".join(i + "\n" for i in sorted(ids))).encode("utf-8") for s, ids in per_source.items()}
    for name, blob in new.items():
        path = os.path.join(val_dir, name)
        if os.path.exists(path):
            if open(path, "rb").read() != blob:
                raise RuntimeError(f"STOP: validation split mismatch for {path}; refusing to overwrite (D1 step 1)")
        else:
            tmp = path + ".tmp"
            with open(tmp, "wb") as f:
                f.write(blob)
            os.replace(tmp, path)
    names = sorted(n for n in os.listdir(val_dir) if n.endswith(".txt"))
    sums = "".join(f"{hashlib.sha256(open(os.path.join(val_dir, n), 'rb').read()).hexdigest()}  {n}\n" for n in names)
    with open(os.path.join(val_dir, "SHA256SUMS"), "w") as f:
        f.write(sums)


# ---------------------------------------------------------------- step 2: clean

# Fixed list of 100 common English stopwords (D1 step 2). Do not edit without a new decision entry.
STOPWORDS = frozenset("""
the of and to a in is that for it as was with be by on not he i this
are or his from at which but have an they you were her she there been their one all we
can has more if will would so no what up its about into than them only other new some could
time these two may then do first any my now such like our over man me even most made after
also did many before must through back years where much your who out said when just how very well should
""".split())
assert len(STOPWORDS) == 100, len(STOPWORDS)

_PUNCT = string.punctuation + "“”‘’«»—–…"


def stopword_share(text: str) -> float:
    words = text.split()
    if not words:
        return 0.0
    hits = sum(1 for w in words if w.lower().strip(_PUNCT) in STOPWORDS)
    return hits / len(words)


BOOK_ENGLISH_MIN = 0.15  # D-decision 2026-12-20: whole-book cut; observed gap 0.068 (non-English) .. 0.262 (English)


def book_is_english(text: str) -> tuple[bool, float]:
    """Book-level language gate for OpenStax (Himank, 2026-12-20): exclude translated books whole."""
    share = stopword_share(text)
    return share >= BOOK_ENGLISH_MIN, share


def clean(text: str, is_code: bool) -> tuple[str | None, str]:
    """D1 step 2. Returns (cleaned_text, "") or (None, drop_reason)."""
    t = unicodedata.normalize("NFC", text).strip()
    if len(t) < (100 if is_code else 200):
        return None, "too_short"
    if len(t) > 200_000:
        return None, "too_long"
    if not is_code and stopword_share(t) < 0.05:
        return None, "not_english"
    return t, ""


# ---------------------------------------------------------------- tokens, n-gram hashes, MinHash

_TOKEN_RE = re.compile(r"[^\W_]+")
_P = np.uint64(1099511628211)  # FNV prime, used as the polynomial base for rolling n-gram hashes
NUM_PERM, BANDS, ROWS = 128, 16, 8
_rng = np.random.default_rng(20261220)
PERM_A = (_rng.integers(1, 2**63, NUM_PERM, dtype=np.uint64) | np.uint64(1))  # odd multipliers
PERM_B = _rng.integers(0, 2**63, NUM_PERM, dtype=np.uint64)


def tokens(text: str) -> list[str]:
    """Lowercase, then runs of letters and digits (D1 step 4). Also used as the 'words' for MinHash."""
    return _TOKEN_RE.findall(text.lower())


def token_hashes(toks: list[str]) -> np.ndarray:
    return np.fromiter((hash(t) for t in toks), dtype=np.int64, count=len(toks)).view(np.uint64)


def ngram_hashes(h: np.ndarray, k: int) -> np.ndarray:
    """Rolling polynomial hash of every k-gram of the token-hash array (uint64, wraps mod 2^64)."""
    n = len(h) - k + 1
    if n <= 0:
        return np.empty(0, dtype=np.uint64)
    acc = np.zeros(n, dtype=np.uint64)
    with np.errstate(over="ignore"):
        for j in range(k):
            acc = acc * _P + h[j:j + n]
    return acc


def minhash(shingles: np.ndarray) -> np.ndarray:
    """128-permutation MinHash over 64-bit shingle hashes: top 32 bits of (a*x + b) mod 2^64."""
    if len(shingles) == 0:
        return np.full(NUM_PERM, np.iinfo(np.uint32).max, dtype=np.uint32)
    with np.errstate(over="ignore"):
        v = (shingles[None, :] * PERM_A[:, None] + PERM_B[:, None]) >> np.uint64(32)
    return v.min(axis=1).astype(np.uint32)


def exact_key(text: str) -> bytes:
    """D1 step 3 exact dedup: SHA-256 of lowercased text with whitespace collapsed (first 16 bytes kept)."""
    return hashlib.sha256(" ".join(text.lower().split()).encode("utf-8")).digest()[:16]


# ---------------------------------------------------------------- step 4: contamination

class Contamination:
    """D1 step 4: 13-token spans from eval prompt+reference; whole-prompt match for prompts under 13 tokens."""

    K = 13

    def __init__(self, items: list[dict]):
        require_hashseed()
        self.long: dict[int, set] = {}            # 13-gram hash -> eval ids
        self.long_tokens: dict[int, tuple] = {}   # hash -> token tuple, to confirm hits exactly
        self.short: dict[int, dict[int, set]] = {}  # length -> hash -> eval ids
        self.short_tokens: dict[tuple[int, int], tuple] = {}
        for it in items:
            for field in ("prompt", "reference"):
                toks = tokens(str(it.get(field, "")))
                if len(toks) >= self.K:
                    hs = ngram_hashes(token_hashes(toks), self.K)
                    for i, hv in enumerate(hs.tolist()):
                        self.long.setdefault(hv, set()).add(it["id"])
                        self.long_tokens[hv] = tuple(toks[i:i + self.K])
            ptoks = tokens(str(it.get("prompt", "")))
            if 0 < len(ptoks) < self.K:
                hv = int(ngram_hashes(token_hashes(ptoks), len(ptoks))[0])
                self.short.setdefault(len(ptoks), {}).setdefault(hv, set()).add(it["id"])
                self.short_tokens[(len(ptoks), hv)] = tuple(ptoks)
        self.long_keys = np.fromiter(self.long.keys(), dtype=np.uint64)

    def hits(self, toks: list[str], th: np.ndarray) -> set:
        found: set = set()
        if len(th) >= self.K and len(self.long_keys):
            g = ngram_hashes(th, self.K)
            idx = np.nonzero(np.isin(g, self.long_keys))[0]
            for i in idx.tolist():
                hv = int(g[i])
                if tuple(toks[i:i + self.K]) == self.long_tokens[hv]:  # confirm: no hash false positives
                    found |= self.long[hv]
        for L, table in self.short.items():
            if len(th) < L:
                continue
            g = ngram_hashes(th, L)
            keys = np.fromiter(table.keys(), dtype=np.uint64)
            idx = np.nonzero(np.isin(g, keys))[0]
            for i in idx.tolist():
                hv = int(g[i])
                if tuple(toks[i:i + L]) == self.short_tokens[(L, hv)]:
                    found |= table[hv]
        return found


# ---------------------------------------------------------------- step 5: personal data

_EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")
# +CC followed by 2-4 groups separated by a space or dash; 8-15 digits in total; not preceded by a word char or '+'
_PHONE_INTL_RE = re.compile(r"(?<![\w+])\+\d{1,3}(?:[ -]\d{1,4}){2,4}(?![\d])")
_PHONE_US_RE = re.compile(r"(?<![\w(])\(\d{3}\) ?\d{3}-\d{4}(?!\d)")  # D18: space after ")" optional
# Decision 2026-12-20 (Himank, G2 review): bare North American numbers, NNN-NNN-NNNN or NNN.NNN.NNNN with one
# separator; area code and exchange start 2-9 (NANP), which spares DOIs, fake 123-456-7890 fixtures, ISBNs, versions.
_PHONE_NANP_RE = re.compile(r"(?<![\w./-])[2-9]\d{2}([-.])[2-9]\d{2}\1\d{4}(?![\w-]|\.\d)")
_IPV4_RE = re.compile(r"(?<![\w.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?!\w|\.\d)")
_IP_CUE_RE = re.compile(r"(?i)\bip\b|\baddress|\bserver|\bhost|://")


def scrub_pii(text: str) -> tuple[str, dict[str, int]]:
    counts = {"email": 0, "phone": 0, "ip": 0}

    def _email(m):
        counts["email"] += 1
        return "<|email|>"

    def _phone_intl(m):
        digits = sum(c.isdigit() for c in m.group(0))
        if not 8 <= digits <= 15:
            return m.group(0)
        counts["phone"] += 1
        return "<|phone|>"

    def _phone_us(m):
        counts["phone"] += 1
        return "<|phone|>"

    def _ip(m):
        # Decision 2026-12-20 (Himank): scrub only with an IP cue within 40 chars before the match, so textbook
        # section/exercise numbers ("Exercise 4.1.1.7") and version strings survive.
        if not _IP_CUE_RE.search(m.string[max(0, m.start() - 40):m.start()]):
            return m.group(0)
        parts = [int(p) for p in m.groups()]
        if any(p > 255 for p in parts) or any(len(g) > 1 and g[0] == "0" for g in m.groups()):
            return m.group(0)
        if not ipaddress.IPv4Address(".".join(map(str, parts))).is_global:
            return m.group(0)
        counts["ip"] += 1
        return "<|ip|>"

    text = _EMAIL_RE.sub(_email, text)
    text = _PHONE_US_RE.sub(_phone_us, text)
    text = _PHONE_NANP_RE.sub(_phone_us, text)
    text = _PHONE_INTL_RE.sub(_phone_intl, text)
    text = _IPV4_RE.sub(_ip, text)
    return text, counts


# ---------------------------------------------------------------- step 6: output

def doc_line(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n"


def openstax_chunks(text: str, limit: int = 8000) -> list[str]:
    """Split at blank-line paragraph boundaries into chunks of at most `limit` chars.
    A single paragraph longer than `limit` is hard-split at `limit` (logged by the caller)."""
    paras = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks, cur = [], ""
    for p in paras:
        while len(p) > limit:
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(p[:limit])
            p = p[limit:]
        cand = p if not cur else cur + "\n\n" + p
        if len(cand) <= limit:
            cur = cand
        else:
            chunks.append(cur)
            cur = p
    if cur:
        chunks.append(cur)
    return chunks
