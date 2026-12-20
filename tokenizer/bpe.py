"""From-scratch byte-level BPE tokenizer (Contract T1).

Dependencies: Python standard library only (numpy is permitted by contract but
not needed for the indexed heap algorithm).
"""

from __future__ import annotations

from collections import Counter, defaultdict
import heapq
import json
import operator
import re
import time
from typing import Iterable
import warnings


# Pre-splitting regex using Python stdlib `re` only.
# Covers all 1,112,064 valid Unicode scalar values losslessly:
#   1. Common English contractions (case-insensitive)
#   2. Optional single ASCII space + Unicode letter runs (excluding digits & '_')
#   3. Single Unicode decimal digits (one at a time for learnable arithmetic)
#   4. Optional single ASCII space + punctuation/symbols/underscores
#   5. Newline runs (\r, \n) kept intact (preserves \r\n)
#   6. Horizontal whitespace runs, preserving a trailing space before a non-digit
#      non-space character so that space attaches to the next letter/punct piece
#   7. Any remaining horizontal whitespace run
DEFAULT_PATTERN = (
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)"
    r"| ?[^\W\d_]+"
    r"|\d"
    r"| ?(?:[^\s\w]|_)+"
    r"|[\r\n]+"
    r"|[^\S\r\n]+(?=[ ][^\s\d])"
    r"|[^\S\r\n]+"
)

_FORMAT_VERSION = 1
_LONG_PIECE_THRESHOLD = 64
_CACHE_MAX_PIECE_LEN = 256
_ENCODE_CACHE_MAX = 65_536


class Tokenizer:
    """Byte-level BPE tokenizer with deterministic training and JSON I/O."""

    # Order is load-bearing: appended only, never reordered (ids are 256 + n_merges + index).
    # D23 (Himank, 2026-12-20): calculator tool tokens; plus 8 reserved slots so later tools need no retrain.
    SPECIAL_TOKENS = ["<|bos|>", "<|eos|>", "<|user|>", "<|assistant|>", "<|pad|>",
                      "<|calc|>", "<|result|>", "<|end_calc|>"] + [f"<|reserved_{i}|>" for i in range(8)]

    def __init__(
        self,
        merges: list[tuple[int, int]] | None = None,
        *,
        pattern: str = DEFAULT_PATTERN,
        special_tokens: list[str] | None = None,
    ) -> None:
        if not isinstance(pattern, str) or not pattern:
            raise ValueError("Pattern must be a non-empty str.")
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            raise ValueError(f"Invalid regex pattern: {exc}") from exc
        if compiled.groups != 0:
            raise ValueError(
                "Pre-split regex pattern must not contain capturing groups "
                "(use non-capturing '(?:...)' groups instead)."
            )
        self._pattern_str: str = pattern
        self._pattern: re.Pattern[str] = compiled

        specials = list(self.SPECIAL_TOKENS if special_tokens is None else special_tokens)
        if len(specials) != len(set(specials)):
            raise ValueError("Special tokens must be unique.")
        self._special_tokens: list[str] = specials

        merge_list: list[tuple[int, int]] = []
        if merges is not None:
            for idx, pair in enumerate(merges):
                if len(pair) != 2:
                    raise ValueError(f"Invalid merge pair length at index {idx}: {pair!r}")
                a_raw, b_raw = pair
                if isinstance(a_raw, bool) or isinstance(b_raw, bool):
                    raise TypeError(f"Merge IDs must be ints, got bool at index {idx}")
                try:
                    a = operator.index(a_raw)
                    b = operator.index(b_raw)
                except TypeError as exc:
                    raise TypeError(
                        f"Merge IDs must be integers at index {idx}: {pair!r}"
                    ) from exc
                merge_list.append((a, b))

        # Build byte vocabulary:
        #   0..255                     : raw bytes
        #   256..256 + M - 1           : merges in rank order
        #   256 + M..vocab_size - 1    : special tokens in SPECIAL_TOKENS order
        id_to_bytes: list[bytes] = [bytes([i]) for i in range(256)]
        merge_rank: dict[tuple[int, int], int] = {}

        for idx, (a, b) in enumerate(merge_list):
            new_id = 256 + idx
            if not (0 <= a < new_id and 0 <= b < new_id):
                raise ValueError(
                    f"Invalid merge at index {idx}: ({a}, {b}) for new_id={new_id}"
                )
            if (a, b) in merge_rank:
                raise ValueError(f"Duplicate merge pair at index {idx}: ({a}, {b})")
            merge_rank[(a, b)] = new_id
            id_to_bytes.append(id_to_bytes[a] + id_to_bytes[b])

        self._merges: list[tuple[int, int]] = merge_list
        self._merge_rank: dict[tuple[int, int], int] = merge_rank

        special_to_id: dict[str, int] = {}
        for tok in self._special_tokens:
            if not isinstance(tok, str) or not tok:
                raise ValueError(f"Special token must be a non-empty str, got {tok!r}")
            tok_id = len(id_to_bytes)
            special_to_id[tok] = tok_id
            id_to_bytes.append(tok.encode("utf-8"))

        self._special_to_id: dict[str, int] = special_to_id
        self._id_to_bytes: list[bytes] = id_to_bytes
        self._vocab_size: int = len(id_to_bytes)

        # Precompile special-token splitter (longest match first for safety)
        if self._special_tokens:
            ordered = sorted(self._special_tokens, key=len, reverse=True)
            self._special_pattern: re.Pattern[str] | None = re.compile(
                "(" + "|".join(re.escape(tok) for tok in ordered) + ")"
            )
        else:
            self._special_pattern = None

        # Bounded piece-level encode cache (piece str -> tuple of token IDs)
        self._encode_cache: dict[str, tuple[int, ...]] = {}

    @property
    def vocab_size(self) -> int:
        return self._vocab_size

    def special_id(self, token: str) -> int:
        if token not in self._special_to_id:
            raise KeyError(f"Unknown special token: {token!r}")
        return self._special_to_id[token]

    @classmethod
    def train(
        cls,
        text_iter: Iterable[str],
        vocab_size: int,
        verbose: bool = False,
    ) -> "Tokenizer":
        if isinstance(text_iter, (str, bytes)):
            raise TypeError(
                "text_iter must be an iterable of strings, not a single str or bytes"
            )
        min_vocab = 256 + len(cls.SPECIAL_TOKENS)
        if isinstance(vocab_size, bool):
            raise ValueError(
                f"vocab_size must be an int >= {min_vocab}, got bool {vocab_size!r}"
            )
        try:
            vocab_size_int = operator.index(vocab_size)
        except TypeError as exc:
            raise ValueError(
                f"vocab_size must be an int >= {min_vocab} "
                f"(256 bytes + {len(cls.SPECIAL_TOKENS)} special tokens), got {vocab_size!r}"
            ) from exc
        if vocab_size_int < min_vocab:
            raise ValueError(
                f"vocab_size must be an int >= {min_vocab} "
                f"(256 bytes + {len(cls.SPECIAL_TOKENS)} special tokens), got {vocab_size!r}"
            )

        num_merges = vocab_size_int - min_vocab
        pattern = re.compile(DEFAULT_PATTERN)
        t_start = time.perf_counter()

        # Step 1: Pre-split text into string piece counts (runs Counter.update in C)
        piece_counts: Counter[str] = Counter()
        findall = pattern.findall
        for doc in text_iter:
            if not isinstance(doc, str):
                raise TypeError(
                    f"text_iter must yield str elements, got {type(doc).__name__}"
                )
            if doc:
                piece_counts.update(findall(doc))

        # Step 2: Build unique word token arrays and initial pair counts/index
        words: list[list[int]] = []
        counts: list[int] = []
        pair_counts: dict[tuple[int, int], int] = defaultdict(int)
        pair_to_words: dict[tuple[int, int], set[int]] = defaultdict(set)

        for piece, freq in piece_counts.items():
            raw = piece.encode("utf-8")
            if len(raw) < 2:
                continue
            w_id = len(words)
            toks = list(raw)
            words.append(toks)
            counts.append(freq)
            for i in range(len(toks) - 1):
                p = (toks[i], toks[i + 1])
                pair_counts[p] += freq
                pair_to_words[p].add(w_id)

        # Release piece_counts before main merge loop
        del piece_counts

        if verbose:
            elapsed = time.perf_counter() - t_start
            print(
                f"[Tokenizer.train] Pre-split done in {elapsed:.2f}s: "
                f"{len(words):,} mergeable unique pieces, {len(pair_counts):,} initial pairs"
            )

        # Step 3: Lazy max-heap keyed by (-count, (a, b))
        # Min-heap pops largest count first; ties break by lowest (a, b) pair.
        heap: list[tuple[int, tuple[int, int]]] = [
            (-cnt, pair) for pair, cnt in pair_counts.items() if cnt >= 2
        ]
        heapq.heapify(heap)

        merges: list[tuple[int, int]] = []
        heappop = heapq.heappop
        heappush = heapq.heappush
        last_log = time.perf_counter()

        while len(merges) < num_merges and heap:
            neg_cnt, best_pair = heappop(heap)
            expected_cnt = -neg_cnt
            actual_cnt = pair_counts.get(best_pair, 0)

            if actual_cnt < 2:
                continue
            if actual_cnt < expected_cnt:
                # Existing pair counts only decrease; re-insert at true count.
                heappush(heap, (-actual_cnt, best_pair))
                continue

            # Exact best pair confirmed: actual_cnt == expected_cnt >= 2
            a, b = best_pair
            new_id = 256 + len(merges)
            merges.append(best_pair)
            del pair_counts[best_pair]

            affected_words = pair_to_words.pop(best_pair, None)
            if not affected_words:
                continue

            created_pairs: set[tuple[int, int]] = set()

            for w_id in affected_words:
                toks = words[w_id]
                n = len(toks)
                if n < 2:
                    continue

                # Find non-overlapping left-to-right occurrences of (a, b)
                merged_pos: list[int] = []
                i = 0
                limit = n - 1
                while i < limit:
                    if toks[i] == a and toks[i + 1] == b:
                        merged_pos.append(i)
                        i += 2
                    else:
                        i += 1

                if not merged_pos:
                    continue

                freq = counts[w_id]
                num_m = len(merged_pos)
                prev_m = -999

                for k in range(num_m):
                    m = merged_pos[k]

                    # Left boundary (skipped if adjacent to previous merge)
                    if m > 0 and prev_m != m - 2:
                        left_tok = toks[m - 1]
                        p_old = (left_tok, a)
                        if p_old != best_pair:
                            rem = pair_counts.get(p_old, 0) - freq
                            if rem > 0:
                                pair_counts[p_old] = rem
                            elif p_old in pair_counts:
                                del pair_counts[p_old]

                        p_new = (left_tok, new_id)
                        pair_counts[p_new] += freq
                        pair_to_words[p_new].add(w_id)
                        created_pairs.add(p_new)

                    # Right boundary
                    if m + 2 < n:
                        right_old = toks[m + 2]
                        p_old = (b, right_old)
                        if p_old != best_pair:
                            rem = pair_counts.get(p_old, 0) - freq
                            if rem > 0:
                                pair_counts[p_old] = rem
                            elif p_old in pair_counts:
                                del pair_counts[p_old]

                        if k + 1 < num_m and merged_pos[k + 1] == m + 2:
                            p_new = (new_id, new_id)
                        else:
                            p_new = (new_id, right_old)
                        pair_counts[p_new] += freq
                        pair_to_words[p_new].add(w_id)
                        created_pairs.add(p_new)

                    prev_m = m

                # Rebuild token list for this word
                new_toks: list[int] = []
                last = 0
                for m in merged_pos:
                    if m > last:
                        new_toks.extend(toks[last:m])
                    new_toks.append(new_id)
                    last = m + 2
                if last < n:
                    new_toks.extend(toks[last:])
                words[w_id] = new_toks

            for p in created_pairs:
                cnt = pair_counts.get(p, 0)
                if cnt >= 2:
                    heappush(heap, (-cnt, p))

            if verbose:
                done = len(merges)
                now = time.perf_counter()
                if done == num_merges or done % 1000 == 0 or (now - last_log) >= 5.0:
                    elapsed = now - t_start
                    print(
                        f"[Tokenizer.train] merge {done:,}/{num_merges:,} "
                        f"pair={best_pair} -> {new_id} (count={actual_cnt:,}) "
                        f"elapsed={elapsed:.2f}s"
                    )
                    last_log = now

        if len(merges) < num_merges:
            actual_vocab = min_vocab + len(merges)
            warnings.warn(
                f"Tokenizer.train stopped early after {len(merges):,}/{num_merges:,} merges "
                f"(no adjacent pair with count >= 2 remaining). "
                f"Returning vocab_size={actual_vocab:,} instead of requested {vocab_size_int:,}; "
                f"special token IDs start at {256 + len(merges):,}.",
                UserWarning,
                stacklevel=2,
            )

        if verbose:
            elapsed = time.perf_counter() - t_start
            print(
                f"[Tokenizer.train] Finished {len(merges):,} merges "
                f"(vocab_size={min_vocab + len(merges):,}) in {elapsed:.2f}s"
            )

        return cls(merges=merges, pattern=DEFAULT_PATTERN, special_tokens=list(cls.SPECIAL_TOKENS))

    def _encode_bytes_short(self, raw: bytes) -> list[int]:
        """Exact BPE encoding for short byte pieces (fast tight loop)."""
        ids = list(raw)
        n = len(ids)
        if n < 2:
            return ids

        merge_rank = self._merge_rank
        get_rank = merge_rank.get

        while n >= 2:
            best_rank = None
            best_pair = None
            for i in range(n - 1):
                pair = (ids[i], ids[i + 1])
                rank = get_rank(pair)
                if rank is not None and (best_rank is None or rank < best_rank):
                    best_rank = rank
                    best_pair = pair

            if best_rank is None:
                break

            a, b = best_pair
            new_ids: list[int] = []
            i = 0
            while i < n:
                if i < n - 1 and ids[i] == a and ids[i + 1] == b:
                    new_ids.append(best_rank)
                    i += 2
                else:
                    new_ids.append(ids[i])
                    i += 1
            ids = new_ids
            n = len(ids)

        return ids

    def _encode_bytes_long(self, raw: bytes) -> list[int]:
        """Exact O(L log L) BPE encoding via doubly-linked list + (rank, pos) heap."""
        n = len(raw)
        if n < 2:
            return list(raw)

        vals = list(raw)
        prev = list(range(-1, n - 1))
        nxt = list(range(1, n)) + [-1]
        alive = [True] * n

        get_rank = self._merge_rank.get
        heap: list[tuple[int, int]] = []
        for i in range(n - 1):
            rank = get_rank((vals[i], vals[i + 1]))
            if rank is not None:
                heap.append((rank, i))
        heapq.heapify(heap)

        heappop = heapq.heappop
        heappush = heapq.heappush

        while heap:
            rank, pos = heappop(heap)
            if not alive[pos]:
                continue
            r = nxt[pos]
            if r == -1 or not alive[r]:
                continue
            # Exact validation: each merge pair maps to a unique rank/token ID
            if get_rank((vals[pos], vals[r])) != rank:
                continue

            # Merge pos and r into pos
            vals[pos] = rank
            alive[r] = False
            rr = nxt[r]
            nxt[pos] = rr
            if rr != -1:
                prev[rr] = pos

            # Check newly formed left and right pairs
            l = prev[pos]
            if l != -1:
                l_rank = get_rank((vals[l], rank))
                if l_rank is not None:
                    heappush(heap, (l_rank, l))
            if rr != -1:
                r_rank = get_rank((rank, vals[rr]))
                if r_rank is not None:
                    heappush(heap, (r_rank, pos))

        out: list[int] = []
        cur = 0
        while cur != -1:
            out.append(vals[cur])
            cur = nxt[cur]
        return out

    def _encode_ordinary(self, text: str) -> list[int]:
        if not text:
            return []
        if not self._merge_rank:
            return list(text.encode("utf-8"))

        out: list[int] = []
        extend = out.extend
        cache = self._encode_cache
        cache_get = cache.get

        for piece in self._pattern.findall(text):
            cached = cache_get(piece)
            if cached is not None:
                extend(cached)
                continue

            raw = piece.encode("utf-8")
            if len(raw) <= _LONG_PIECE_THRESHOLD:
                ids = self._encode_bytes_short(raw)
            else:
                ids = self._encode_bytes_long(raw)

            if len(piece) <= _CACHE_MAX_PIECE_LEN:
                if len(cache) >= _ENCODE_CACHE_MAX:
                    cache.clear()
                cache[piece] = tuple(ids)
            extend(ids)

        return out

    def encode(self, text: str, allow_special: bool = False) -> list[int]:
        if not isinstance(text, str):
            raise TypeError(f"encode expects str, got {type(text).__name__}")
        if not text:
            return []

        if not allow_special or self._special_pattern is None:
            return self._encode_ordinary(text)

        out: list[int] = []
        special_to_id = self._special_to_id
        for segment in self._special_pattern.split(text):
            if not segment:
                continue
            sid = special_to_id.get(segment)
            if sid is not None:
                out.append(sid)
            else:
                out.extend(self._encode_ordinary(segment))
        return out

    def decode(self, ids: list[int]) -> str:
        id_to_bytes = self._id_to_bytes
        vocab_size = self._vocab_size
        chunks: list[bytes] = []
        append = chunks.append
        for tok_id in ids:
            if isinstance(tok_id, bool):
                raise TypeError("Token ID must be int, got bool")
            try:
                idx = operator.index(tok_id)
            except TypeError as exc:
                raise TypeError(
                    f"Token ID must be an integer, got {type(tok_id).__name__}"
                ) from exc
            if idx < 0 or idx >= vocab_size:
                raise ValueError(
                    f"Token ID out of range [0, {vocab_size - 1}]: {idx}"
                )
            append(id_to_bytes[idx])
        return b"".join(chunks).decode("utf-8", errors="replace")

    def save(self, path: str) -> None:
        payload = {
            "version": _FORMAT_VERSION,
            "pattern": self._pattern_str,
            "special_tokens": list(self._special_tokens),
            "merges": [[a, b] for a, b in self._merges],
        }
        serialized = (
            json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
            + "\n"
        )
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(serialized)

    @classmethod
    def load(cls, path: str) -> "Tokenizer":
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if not isinstance(data, dict):
            raise ValueError("Tokenizer JSON root must be an object.")
        version = data.get("version")
        if type(version) is not int or version != _FORMAT_VERSION:
            raise ValueError(f"Unsupported tokenizer format version: {version!r}")

        pattern = data.get("pattern")
        if not isinstance(pattern, str) or not pattern:
            raise ValueError("Tokenizer JSON missing valid 'pattern'.")

        special_tokens = data.get("special_tokens")
        if not isinstance(special_tokens, list) or not all(
            isinstance(t, str) and t for t in special_tokens
        ):
            raise ValueError("Tokenizer JSON missing valid 'special_tokens' list.")

        raw_merges = data.get("merges")
        if not isinstance(raw_merges, list):
            raise ValueError("Tokenizer JSON missing valid 'merges' list.")

        merges: list[tuple[int, int]] = []
        for idx, pair in enumerate(raw_merges):
            if (
                not isinstance(pair, list)
                or len(pair) != 2
                or not isinstance(pair[0], int)
                or isinstance(pair[0], bool)
                or not isinstance(pair[1], int)
                or isinstance(pair[1], bool)
            ):
                raise ValueError(f"Invalid merge entry at index {idx}: {pair!r}")
            merges.append((pair[0], pair[1]))

        return cls(merges=merges, pattern=pattern, special_tokens=special_tokens)
