"""Tests for the from-scratch byte-level BPE tokenizer (Contract T1).

Compatible with both `python -m pytest tokenizer` and `python -m unittest`.
"""

from __future__ import annotations

from collections import Counter
import json
import os
import random
import re
import tempfile
import unittest
import warnings

import numpy as np

from tokenizer.bpe import DEFAULT_PATTERN, Tokenizer


def _brute_force_train_merges(
    texts: list[str], num_merges: int
) -> list[tuple[int, int]]:
    """Reference O(M * N) BPE trainer for differential equivalence testing."""
    pat = re.compile(DEFAULT_PATTERN)
    piece_counts: Counter[str] = Counter()
    for doc in texts:
        piece_counts.update(pat.findall(doc))

    words = [list(p.encode("utf-8")) for p in piece_counts if len(p.encode("utf-8")) >= 2]
    freqs = [c for p, c in piece_counts.items() if len(p.encode("utf-8")) >= 2]
    merges: list[tuple[int, int]] = []

    for step in range(num_merges):
        pair_counts: Counter[tuple[int, int]] = Counter()
        for w, f in zip(words, freqs):
            for i in range(len(w) - 1):
                pair_counts[(w[i], w[i + 1])] += f
        if not pair_counts:
            break
        best_pair, best_cnt = min(
            pair_counts.items(), key=lambda kv: (-kv[1], kv[0])
        )
        if best_cnt < 2:
            break
        new_id = 256 + step
        merges.append(best_pair)
        a, b = best_pair
        for idx, w in enumerate(words):
            out: list[int] = []
            i = 0
            n = len(w)
            while i < n:
                if i < n - 1 and w[i] == a and w[i + 1] == b:
                    out.append(new_id)
                    i += 2
                else:
                    out.append(w[i])
                    i += 1
            words[idx] = out

    return merges


def _build_round_trip_corpus() -> list[str]:
    """Fixed set of 220+ varied UTF-8 strings covering required edge cases."""
    strings: list[str] = [
        "",
        " ",
        "   ",
        "\t",
        "\t\t\t",
        "\n",
        "\r",
        "\r\n",
        "\r\n\r\n",
        " \r\n\t ",
        "a",
        "0",
        "1234567890",
        "Hello, world!",
        "It's a test; we're checking contractions: I've, you'll, she'd, he's, don't, I'M, WE'RE.",
        # Special token strings (must round-trip as plain text when allow_special=False)
        "<|bos|>",
        "<|eos|>",
        "<|user|>",
        "<|assistant|>",
        "<|pad|>",
        "<|bos|>Hello <|user|> world<|assistant|>!<|eos|><|pad|>",
        # Emoji & ZWJ sequences & flags & skin tones
        "🚀",
        "🚀🔥✨🎉🧠",
        "👨‍👩‍👧‍👦",
        "👩‍💻👍🏽🇺🇸🇮🇳🇯🇵",
        "café naïve résumé über façade",
        "Ελληνικά русский العربية עברית हिन्दी 한국어 ไทย",
        # CJK (Chinese, Japanese, Korean, mixed with punctuation and digits)
        "日本語のテキスト処理とトークナイザのテスト12345。",
        "中文测试：字节级BPE分词器，包含标点符号、数字2026和English混合！",
        "한국어 문장 테스트입니다. 숫자 42와 기호 @#$% 포함.",
        # LaTeX & physics & math
        r"\frac{1}{2} m v^2 + m g h = E_{\text{total}}",
        r"\int_{-\infty}^{\infty} e^{-x^2} \, dx = \sqrt{\pi}",
        r"\begin{pmatrix} a & b \\ c & d \end{pmatrix} \mathbf{x} = \lambda \mathbf{x}",
        r"\nabla \times \mathbf{E} = -\frac{\partial \mathbf{B}}{\partial t}",
        r"$\sum_{k=1}^{n} k^2 = \frac{n(n+1)(2n+1)}{6}$",
        # Code (Python, C, SQL, JSON, shell, tabs, CRLF)
        "def fib(n: int) -> int:\r\n    return n if n < 2 else fib(n - 1) + fib(n - 2)\r\n",
        "for (int i = 0; i < n; ++i) {\n\tsum += arr[i] * 2;\n}\n",
        '{"key": [1, 2, 3], "nested": {"ok": true, "msg": "a\\nb\\tc"}}',
        "SELECT id, COUNT(*) FROM events WHERE ts >= '2026-01-01' GROUP BY 1;",
        "#!/usr/bin/env bash\nset -euo pipefail\necho \"$HOME\" | awk '{print $1}'\n",
        # Control chars, NUL byte, BMP & astral plane boundaries
        "\x00",
        "null\x00byte\x01\x02\x1f\x7fend",
        "\u0080\u00ff\u07ff\u0800\uffff\U00010000\U0010ffff",
        # Long single-piece runs (>64 bytes to exercise the O(L log L) encoder path)
        "a" * 200,
        "ab" * 150,
        "=" * 250,
        "🚀" * 80,
        "日本語漢字" * 40,
        "   \t\t   " * 30,
        "\r\n" * 100,
    ]

    # Deterministically add 170+ diverse synthetic strings so total > 220
    rng = random.Random(20261219)
    alphabets = [
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ ",
        "0123456789+-*/=()[]{}.,;:!?",
        " \t\r\n",
        "αβγδεζηθλμπσφψω∑∫√∞≠≤≥±×÷",
        "漢字かなカナ中文한글",
        "🚀🔥⚡🎯🧪📐💻🐍",
        "éèêëàâäîïôöùûüçñß",
        "<|bos|><|eos|>_\\",
    ]
    for idx in range(175):
        pool = alphabets[idx % len(alphabets)] + alphabets[(idx * 3 + 1) % len(alphabets)]
        length = rng.randint(1, 140)
        strings.append("".join(rng.choice(pool) for _ in range(length)))

    assert len(strings) >= 200
    return strings


class TestTokenizerContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.round_trip_strings = _build_round_trip_corpus()
        cls.training_corpus = [
            "The quick brown fox jumps over the lazy dog. " * 20,
            "def train_bpe(text_iter, vocab_size=1024):\r\n    return vocab_size + 123\r\n" * 15,
            r"\frac{1}{2} \sum_{i=1}^{n} x_i^2 = \alpha + \beta " * 15,
            "日本語のテキストと中文测试以及🚀👨‍👩‍👧‍👦 café naïve " * 15,
            "aaabdaaabac " * 25,
            "<|bos|>user prompt<|eos|> <|user|>hi<|assistant|>hello<|pad|> " * 10,
        ]
        cls.tok = Tokenizer.train(cls.training_corpus, vocab_size=400)
        assert cls.tok.vocab_size == 400, f"Expected exact vocab_size=400, got {cls.tok.vocab_size}"

    # 1. Round trip over 200+ varied UTF-8 strings
    def test_01_round_trip_200_plus_strings(self) -> None:
        self.assertGreaterEqual(len(self.round_trip_strings), 200)
        for idx, text in enumerate(self.round_trip_strings):
            ids = self.tok.encode(text, allow_special=False)
            decoded = self.tok.decode(ids)
            self.assertEqual(
                decoded,
                text,
                f"Round-trip failed on string #{idx}: {text!r}",
            )

        # Also verify round-trip with allow_special=True on strings containing specials
        special_cases = [
            "<|bos|>Hello, world!<|eos|>",
            "<|user|>Solve 12 + 34 = ?\r\n<|assistant|>46<|eos|><|pad|>",
            "<|bos|><|eos|><|user|><|assistant|><|pad|>",
            "prefix <|bos|> 日本語 🚀 \t\r\n <|eos|> suffix",
        ]
        for text in special_cases:
            ids = self.tok.encode(text, allow_special=True)
            self.assertEqual(self.tok.decode(ids), text)

    # 2. Determinism: training twice gives byte-identical saved JSON
    def test_02_determinism_byte_identical_json(self) -> None:
        tok_a = Tokenizer.train(self.training_corpus, vocab_size=400)
        tok_b = Tokenizer.train(self.training_corpus, vocab_size=400)

        with tempfile.TemporaryDirectory() as tmpdir:
            path_a = os.path.join(tmpdir, "a.json")
            path_b = os.path.join(tmpdir, "b.json")
            tok_a.save(path_a)
            tok_b.save(path_b)

            with open(path_a, "rb") as fa, open(path_b, "rb") as fb:
                bytes_a = fa.read()
                bytes_b = fb.read()

            self.assertEqual(bytes_a, bytes_b)
            # Ensure valid JSON and single-file schema
            parsed = json.loads(bytes_a.decode("utf-8"))
            self.assertEqual(parsed["special_tokens"], Tokenizer.SPECIAL_TOKENS)
            self.assertEqual(
                256 + len(parsed["merges"]) + len(Tokenizer.SPECIAL_TOKENS),
                tok_a.vocab_size,
            )

    # 3. Save/load gives identical IDs and metadata
    def test_03_save_load_identical_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "tokenizer.json")
            self.tok.save(path)
            reloaded = Tokenizer.load(path)

        self.assertEqual(reloaded.vocab_size, self.tok.vocab_size)
        for sp in Tokenizer.SPECIAL_TOKENS:
            self.assertEqual(reloaded.special_id(sp), self.tok.special_id(sp))

        for text in self.round_trip_strings:
            self.assertEqual(
                reloaded.encode(text, allow_special=False),
                self.tok.encode(text, allow_special=False),
            )

        special_text = "<|bos|><|user|>Hi 2026!<|assistant|>Hello!<|eos|><|pad|>"
        self.assertEqual(
            reloaded.encode(special_text, allow_special=True),
            self.tok.encode(special_text, allow_special=True),
        )

    # 4. Special tokens: only emitted with allow_special=True, IDs at end of vocab
    def test_04_special_tokens_and_id_layout(self) -> None:
        expected_specials = ["<|bos|>", "<|eos|>", "<|user|>", "<|assistant|>", "<|pad|>",
                             "<|calc|>", "<|result|>", "<|end_calc|>"] + [f"<|reserved_{i}|>" for i in range(8)]
        self.assertEqual(Tokenizer.SPECIAL_TOKENS, expected_specials)

        # Verify ID layout: 0..255 bytes, 256..256+M-1 merges, specials at the end
        num_specials = len(expected_specials)
        first_special_id = self.tok.vocab_size - num_specials
        special_ids = set()
        for offset, sp in enumerate(expected_specials):
            sid = self.tok.special_id(sp)
            self.assertEqual(sid, first_special_id + offset)
            special_ids.add(sid)

        with self.assertRaises(KeyError):
            self.tok.special_id("<|unknown|>")

        text = "<|bos|><|user|>hello<|assistant|>world<|eos|><|pad|>"

        # allow_special=False: special strings are encoded as ordinary text
        ordinary_ids = self.tok.encode(text, allow_special=False)
        self.assertTrue(special_ids.isdisjoint(ordinary_ids))
        self.assertEqual(self.tok.decode(ordinary_ids), text)

        # allow_special=True: special strings emit their exact special IDs
        with_special_ids = self.tok.encode(text, allow_special=True)
        self.assertEqual(with_special_ids[0], self.tok.special_id("<|bos|>"))
        self.assertEqual(with_special_ids[1], self.tok.special_id("<|user|>"))
        self.assertIn(self.tok.special_id("<|assistant|>"), with_special_ids)
        self.assertEqual(with_special_ids[-2], self.tok.special_id("<|eos|>"))
        self.assertEqual(with_special_ids[-1], self.tok.special_id("<|pad|>"))
        self.assertEqual(self.tok.decode(with_special_ids), text)

    # 5. Hand-checked merges on tiny hand-made corpora
    def test_05_hand_checked_merges(self) -> None:
        # Corpus 1: "aaabdaaabac" (single letter-run piece)
        # Bytes: a=97, b=98, c=99, d=100
        # Initial sequence: [97, 97, 97, 98, 100, 97, 97, 97, 98, 97, 99]
        #
        # Step 1:
        #   Pairs: (97,97):4, (97,98):2, (98,100):1, (100,97):1, (98,97):1, (97,99):1
        #   Winner: (97, 97) -> 256
        #   Sequence becomes: [256, 97, 98, 100, 256, 97, 98, 97, 99]
        #
        # Step 2:
        #   Pairs: (256,97):2, (97,98):2, (98,100):1, (100,256):1, (98,97):1, (97,99):1
        #   Tie at count=2 between (97,98) and (256,97). Lowest pair wins: (97,98) -> 257.
        #   Sequence becomes: [256, 257, 100, 256, 257, 97, 99]
        #
        # Step 3:
        #   Pairs: (256,257):2, (257,100):1, (100,256):1, (257,97):1, (97,99):1
        #   Winner: (256, 257) -> 258
        #   Sequence becomes: [258, 100, 258, 97, 99]
        #
        # Step 4:
        #   All remaining pairs have count 1 (< 2) -> training stops early with a loud UserWarning.
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            tok = Tokenizer.train(["aaabdaaabac"], vocab_size=300)
        self.assertEqual(len(caught), 1)
        self.assertIn("stopped early", str(caught[0].message))
        expected_merges = [(97, 97), (97, 98), (256, 257)]
        self.assertEqual(tok._merges, expected_merges)
        self.assertEqual(tok.vocab_size, 256 + 3 + len(Tokenizer.SPECIAL_TOKENS))
        self.assertEqual(tok.encode("aaabdaaabac"), [258, 100, 258, 97, 99])
        self.assertEqual(tok.decode([258, 100, 258, 97, 99]), "aaabdaaabac")

        # Corpus 2: word boundaries & single-digit splitting
        # "cat\ncat\ncat\n123\n123"
        # Pieces: "cat" x3, "\n" x4, "1" x2, "2" x2, "3" x2
        # Only "cat" (bytes [99, 97, 116]) has length >= 2.
        # Step 1: (99,97):3 tied with (97,116):3 -> lowest pair (97,116) -> 256
        # Step 2: (99,256):3 -> 257
        # Digits "1", "2", "3" stay single-byte tokens [49], [50], [51].
        with warnings.catch_warnings(record=True) as caught2:
            warnings.simplefilter("always")
            tok2 = Tokenizer.train(["cat\ncat\ncat\n123\n123"], vocab_size=300)
        self.assertEqual(len(caught2), 1)
        self.assertEqual(tok2._merges, [(97, 116), (99, 256)])
        self.assertEqual(tok2.encode("cat\n123"), [257, 10, 49, 50, 51])

    # 6. Compound seam test: fast trainer matches brute-force trainer & short/long encoders agree
    def test_06_equivalence_and_edge_cases(self) -> None:
        tricky_corpus = [
            "aaaaaaa bbbbbbb abababab cbaabc " * 10,
            "xyxyxyxy yxyxyxyx 1234567890 " * 8,
            "🚀👨‍👩‍👧‍👦🚀👨‍👩‍👧‍👦 日本語日本語 " * 6,
        ]
        fast_tok = Tokenizer.train(tricky_corpus, vocab_size=310)
        self.assertEqual(fast_tok.vocab_size, 310)
        ref_merges = _brute_force_train_merges(
            tricky_corpus, 310 - 256 - len(Tokenizer.SPECIAL_TOKENS)
        )
        self.assertEqual(fast_tok._merges, ref_merges)

        # Short-path and O(L log L) long-path encoders must return identical IDs
        # (including >64-byte inputs against both fast_tok and richer self.tok)
        for sample in [
            b"aaaaaaa",
            b"abababababab",
            b"xyxyxyxyyxyxyxyx",
            "🚀👨‍👩‍👧‍👦🚀👨‍👩‍👧‍👦".encode("utf-8"),
            "日本語日本語日本語".encode("utf-8"),
            b"aaabdaaabac" * 10,
            b"The quick brown fox jumps over the lazy dog. " * 4,
        ]:
            self.assertEqual(
                fast_tok._encode_bytes_short(sample),
                fast_tok._encode_bytes_long(sample),
            )
            self.assertEqual(
                self.tok._encode_bytes_short(sample),
                self.tok._encode_bytes_long(sample),
            )

        # Raw byte IDs 0..255 decode cleanly (ASCII 0..127 and multi-byte UTF-8 raw bytes)
        for b in range(128):
            self.assertEqual(self.tok.decode([b]), chr(b))
        for text in ["café", "日本語", "🚀", "👨‍👩‍👧‍👦"]:
            self.assertEqual(self.tok.decode(list(text.encode("utf-8"))), text)

        # Digits are always split one at a time even inside long numbers
        digit_ids = self.tok.encode("20261219")
        self.assertEqual(len(digit_ids), 8)
        self.assertEqual(digit_ids, [ord(c) for c in "20261219"])

        # Decode accepts numpy integer arrays and rejects out-of-range / bool / negative IDs
        arr = np.array(self.tok.encode("hello"), dtype=np.int64)
        self.assertEqual(self.tok.decode(arr), "hello")

        with self.assertRaises(ValueError):
            self.tok.decode([-1])
        with self.assertRaises(ValueError):
            self.tok.decode([self.tok.vocab_size])
        with self.assertRaises(TypeError):
            self.tok.decode([True])
        with self.assertRaises(TypeError):
            Tokenizer.train("not an iterable of docs", vocab_size=300)
        with self.assertRaises(ValueError):
            Tokenizer.train(["hello"], vocab_size=260)
        with self.assertRaises(ValueError):
            Tokenizer.train(["hello"], vocab_size=True)

        # Fail-closed validation on corrupt saved JSON files
        bad_payloads = [
            {"version": True, "pattern": DEFAULT_PATTERN, "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": []},
            {"version": 1.0, "pattern": DEFAULT_PATTERN, "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": []},
            {"version": 2, "pattern": DEFAULT_PATTERN, "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": []},
            {"version": 1, "pattern": "(a)|(b)", "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": []},
            {"version": 1, "pattern": "[unclosed", "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": []},
            {"version": 1, "pattern": DEFAULT_PATTERN, "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": [[0, 999]]},
            {"version": 1, "pattern": DEFAULT_PATTERN, "special_tokens": Tokenizer.SPECIAL_TOKENS, "merges": [[97, 98], [97, 98]]},
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            for idx, payload in enumerate(bad_payloads):
                bad_path = os.path.join(tmpdir, f"bad_{idx}.json")
                with open(bad_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f)
                with self.assertRaises(ValueError, msg=f"Failed to reject payload #{idx}"):
                    Tokenizer.load(bad_path)


if __name__ == "__main__":
    unittest.main()


class CalcTokenTest(unittest.TestCase):
    """D23: calculator markers are real specials, and user text can never forge them."""

    def test_calc_tokens_roundtrip_and_cannot_be_forged(self):
        tok = Tokenizer.train(["12*7.5 is ninety. " * 50, "compute 3+4 then 9/3. " * 50], 300)
        s = "<|calc|>12*7.5<|result|>90<|end_calc|>"
        ids = tok.encode(s, allow_special=True)
        for name in ("<|calc|>", "<|result|>", "<|end_calc|>"):
            self.assertIn(tok.special_id(name), ids)
        self.assertEqual(tok.decode(ids), s)
        plain = tok.encode(s)  # default allow_special=False: markers stay ordinary text
        specials = {tok.special_id(n) for n in Tokenizer.SPECIAL_TOKENS}
        self.assertFalse(specials & set(plain))
        self.assertEqual(tok.decode(plain), s)
        self.assertEqual(len(Tokenizer.SPECIAL_TOKENS), 16)
