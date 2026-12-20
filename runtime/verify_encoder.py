"""Verify C BPE text encoder parity (0 mismatches) and measure encode speed in MB/s.

Implements Contract W2 item 5 verification:
  (a) Every string in the T1 test fixtures (tokenizer/test_bpe.py)
  (b) 2,000 generated strings covering accents, Hindi, CJK, emoji, LaTeX, code,
      control bytes, and long whitespace runs
  (c) 300 chunks of real text from tokenizer/ and eval/ files (read-only)
  Plus end-to-end `--text` vs `--ids` model inference parity and MB/s throughput.

Usage:
    .venv/bin/python -m runtime.verify_encoder
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import statistics
import struct
import subprocess
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parent.parent
RUNTIME_DIR = Path(__file__).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from runtime.export import (  # noqa: E402
    export_vocab,
    export_xlm,
    make_random,
    make_synthetic_tokenizer,
    sha256_file,
)
from tokenizer.bpe import Tokenizer  # noqa: E402
from tokenizer.test_bpe import _build_round_trip_corpus  # noqa: E402


def build_t1_fixtures() -> list[str]:
    """Return every string fixture from tokenizer/test_bpe.py."""
    fixtures = list(_build_round_trip_corpus())
    extra_t1_literals = [
        "<|bos|>Hello, world!<|eos|>",
        "<|user|>Solve 12 + 34 = ?\r\n<|assistant|>46<|eos|><|pad|>",
        "<|bos|><|eos|><|user|><|assistant|><|pad|>",
        "prefix <|bos|> 日本語 🚀 \t\r\n <|eos|> suffix",
        "<|bos|><|user|>Hi 2026!<|assistant|>Hello!<|eos|><|pad|>",
        "<|bos|><|user|>hello<|assistant|>world<|eos|><|pad|>",
        "aaabdaaabac",
        "cat\ncat\ncat\n123\n123",
        "cat\n123",
        "aaaaaaa",
        "abababababab",
        "xyxyxyxyyxyxyxyx",
        "🚀👨‍👩‍👧‍👦🚀👨‍👩‍👧‍👦",
        "日本語日本語日本語",
        "aaabdaaabac" * 10,
        "The quick brown fox jumps over the lazy dog. " * 4,
        "café",
        "日本語",
        "🚀",
        "👨‍👩‍👧‍👦",
        "20261219",
        "hello",
    ]
    fixtures.extend(extra_t1_literals)
    return fixtures


def build_generated_2000(seed: int = 20261220) -> list[str]:
    """Deterministically generate 2,000 strings covering all required W2 categories."""
    rng = random.Random(seed)

    accents = [
        "café naïve résumé über façade piñata Łódź Zürich Ångström œuvre",
        "Crème brûlée, São Paulo, Noël, Garçon,straße, ſweet 'ſ 'S 's 're 've 'll 'd 'm 't",
        "Ελληνικά αβγδεζηθικλμνξοπρστυφχψω — Кириллица привет мир ёжик",
        "e\u0301 a\u0300 o\u0308 n\u0303 c\u0327 A\u030a \u017f\u017f '\u017f 'RE 'VE 'LL 'T 'M 'D",
    ]
    hindi = [
        "नमस्ते दुनिया! हिन्दी भाषा में बाइट-लेवल बीपीई टोकनाइज़र का परीक्षण।",
        "भारत का संविधान अनुच्छेद ३४३ और गणित ९८७६५४३२०१ + १२३ = ?",
        "क्षत्रिय ज्ञान विज्ञान ऋषि आँखें चाँदनींः दुखः कॉफ़ी ज़िंदगी फ़ैसला",
        "हिन्दी English मिश्रित वाक्य: AI मॉडल 2026 में तेज़ी से काम करता है!",
    ]
    cjk = [
        "日本語のテキスト処理：漢字、ひらがな、カタカナ、全角数字１２３４５と空白\u3000テスト。",
        "中文自然语言处理：字节级BPE分词器，支持简体字、繁體字（臺灣/香港）与标点符号！",
        "한국어 자연어 처리 테스트: 한글 음절과 자모 ㄱㄴㄷㅏㅑㅓㅕ 및 숫자 42.",
        "混合CJKテキスト：東京・北京・서울 2026年12月20日【テスト】「引用」『括弧』",
    ]
    emoji = [
        "🚀🔥✨🎉🧠🧪📐💻🐍⚡🌈🌍",
        "👨‍👩‍👧‍👦 👩‍💻 👨‍💻 🏳️‍🌈 🏴‍☠️ 👩🏽‍🔬 👨🏿‍🚀 👍🏻👍🏼👍🏽👍🏾👍🏿",
        "🇺🇸 🇮🇳 🇯🇵 🇩🇪 🇫🇷 🇧🇷 #️⃣ *️⃣ 0️⃣ 1️⃣ 2️⃣ 9️⃣ ❤️❣️✌️☝️☀️❄️",
        "Edge emoji runs: " + "🚀" * 25 + " " + "👨‍👩‍👧‍👦" * 10,
    ]
    latex = [
        r"\frac{1}{2} m v^2 + m g h = E_{\text{total}}, \quad \hbar \omega",
        r"\int_{-\infty}^{\infty} e^{-x^2} \, dx = \sqrt{\pi} \approx 1.7724538509",
        r"\begin{aligned} \nabla \cdot \mathbf{E} &= \frac{\rho}{\varepsilon_0} \\ \nabla \times \mathbf{B} &= \mu_0 \mathbf{J} \end{aligned}",
        r"$\sum_{k=1}^{n} k^3 = \left(\frac{n(n+1)}{2}\right)^2$, Roman Ⅰ Ⅱ Ⅲ Ⅳ Ⅴ Ⅻ, sup x² + y³ = z⁴",
    ]
    code = [
        "def bpe_encode(text: str, allow_special: bool = False) -> list[int]:\n    return [0, 1, 2]\n",
        "for (uint32_t i = 0U; i < n_layers; ++i) {\r\n\tsum += weights[i] * x[i];\r\n}\r\n",
        "SELECT user_id, COUNT(*) AS cnt FROM sessions WHERE active = TRUE AND score >= 0.95 GROUP BY 1;",
        '{"model": "xlm-110m", "dim": 768, "layers": [1, 2, 3], "special": "<|bos|>\\n<|eos|>"}',
        "fn main() -> Result<(), Box<dyn std::error::Error>> { let v: Vec<u32> = (0..64).collect(); Ok(()) }",
    ]
    controls = [
        "\x00",
        "nul\x00mid\x00end",
        "\x01\x02\x03\x04\x05\x06\x07\x08\x0b\x0c\x0e\x0f\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b",
        "fs\x1cgs\x1drs\x1eus\x1fdel\x7fnel\x85nbsp\u00a0nnbsp\u202flsep\u2028psep\u2029bom\ufeff",
        "\u0080\u009f\u07ff\u0800\ud7ff\ue000\ufffd\uffff\U00010000\U0010ffff",
    ]
    whitespace = [
        " " * 120 + "leading_spaces",
        "trailing_spaces" + " " * 130,
        "   \t\t  \u00a0\u2000\u3000  abc",
        "   \t\t  \u00a0\u2000\u3000  123",
        "   \t\t  \u00a0\u2000\u3000  _punct!",
        "\r\n" * 90 + "after_crlf\n\r\n\r" + "\t" * 100 + "   word",
        " \t \t " * 40 + " 's 're 'll  99  --  हिन्दी  日本語  🚀",
    ]

    buckets = [accents, hindi, cjk, emoji, latex, code, controls, whitespace]
    char_pools = [
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ' ",
        "éèêëàâäîïôöùûüçñß Łódź ſ 's 't 're 've 'm 'll 'd",
        "अआइईउऊऋएऐओऔकखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहक्षत्रज्ञ ािीुूृेैोौंँः् ०१२३४५६७८९ ",
        "日本語漢字かなカナ中文测试繁體한국어한글０１２３４５\u3000、。「」",
        "🚀🔥✨🎉🧠👨‍👩‍👧‍👦👩‍💻👍🏽🇺🇸🇮🇳🇯🇵1️⃣#️⃣❤️☀️\u200d\ufe0f ",
        r"\frac{1}{2}\sum_{i=1}^n\alpha\beta\gamma\int_0^\infty x^2 dx = \sqrt{\pi} ⅠⅡⅢ ²³ ",
        "def return if else for while struct uint32_t int8_t -> :: == != <= >= && || _0123456789(){}[];,\n\t\r",
        "\x00\x01\x07\x08\t\n\x0b\x0c\r\x1b\x1c\x1d\x1e\x1f \x7f\x85\u00a0\u1680\u2000\u2009\u2028\u2029\u202f\u205f\u3000",
    ]

    out: list[str] = []
    # 1. Include all base templates and pairwise combinations
    for b in buckets:
        out.extend(b)
    for i, b1 in enumerate(buckets):
        for j, b2 in enumerate(buckets):
            s1 = b1[(i + j) % len(b1)]
            s2 = b2[(i * 3 + j) % len(b2)]
            sep = rng.choice(["", " ", "  ", "   ", "\t", "\r\n", "\n", " 's ", "\x00"])
            out.append(s1 + sep + s2)

    # 2. Fill remaining up to exact 2,000 with diverse single-domain & multi-domain strings
    # including long >64-byte runs (whitespace, letters, CJK, Hindi, emoji, punct, control bytes).
    while len(out) < 2000:
        idx = len(out)
        mode = idx % 10
        if mode < 8:
            pool = char_pools[mode]
            if idx % 3 == 0:
                pool = pool + char_pools[(mode + 3) % len(char_pools)]
            length = rng.randint(1, 220)
            s = "".join(rng.choice(pool) for _ in range(length))
        elif mode == 8:
            # Long whitespace & contraction & lookahead stress (>64..300 chars)
            ws_chars = [" ", " ", " ", "\t", "\u00a0", "\u2000", "\u3000", "\r", "\n", "\x1c", "\x85"]
            tail_choices = ["word", "हिन्दी", "漢字", "12345", "_var", "'s", "'ſ", "🚀", "?!", ""]
            parts = []
            for _ in range(rng.randint(3, 10)):
                parts.append("".join(rng.choice(ws_chars) for _ in range(rng.randint(1, 45))))
                parts.append(rng.choice(tail_choices))
            s = "".join(parts)
        else:
            # Long single-piece BPE heap stress (>64..320 UTF-8 bytes without spaces)
            unit = rng.choice(["ab", "xyz", "हि", "漢字", "🚀", "+=", "éſ", "\x00\x01"])
            s = unit * rng.randint(35, 110)
        out.append(s)

    assert len(out) == 2000
    return out


def build_real_chunks_300() -> list[str]:
    """Read 300 chunks of real text from tokenizer/ and eval/ files (read-only)."""
    rel_files = [
        "tokenizer/bpe.py",
        "tokenizer/test_bpe.py",
        "tokenizer/bench_bpe.py",
        "tokenizer/DECISIONS.md",
        "tokenizer/REPORT.md",
        "eval/bank.jsonl",
        "eval/dev.jsonl",
        "eval/report.jsonl",
        "eval/score.py",
        "eval/split.py",
        "eval/test_score.py",
        "eval/verify_refs.py",
        "eval/DECISIONS.md",
        "eval/REPORT.md",
    ]

    raw_texts: list[str] = []
    missing: list[str] = []
    for rel in rel_files:
        p = REPO_ROOT / rel
        if p.exists():
            raw_texts.append(p.read_text(encoding="utf-8"))
        else:
            missing.append(rel)
    if missing:  # e.g. a public clone without the sealed eval/*.jsonl (D28): the corpus is narrower, say so
        print(f"warning: build_real_chunks_300 sampling {len(rel_files) - len(missing)}/{len(rel_files)} files; "
              f"missing: {', '.join(missing)}", file=sys.stderr)

    if not raw_texts:
        raise RuntimeError("No readable files found in tokenizer/ or eval/")

    chunks: list[str] = []
    # 1. Extract real JSONL prompt/reference texts from eval/bank.jsonl (first 120 lines)
    bank_path = REPO_ROOT / "eval" / "bank.jsonl"
    if bank_path.exists():
        for line in bank_path.read_text(encoding="utf-8").splitlines()[:120]:
            if line.strip():
                chunks.append(line)

    # 2. Extract varied-size sliding chunks (128 B to 2048 B) across all tokenizer/ and eval/ files
    combined = "\n".join(raw_texts)
    sizes = [96, 192, 384, 768, 1536, 2048]
    cursor = 0
    step = max(1, (len(combined) - 2048) // 200)
    idx = 0
    while len(chunks) < 300 and cursor < len(combined):
        sz = sizes[idx % len(sizes)]
        piece = combined[cursor : cursor + sz]
        if piece:
            chunks.append(piece)
        cursor += step
        idx += 1

    while len(chunks) < 300:
        chunks.append(raw_texts[len(chunks) % len(raw_texts)][:512])

    return chunks[:300]


def _sanitizer_env() -> dict[str, str]:
    env = dict(os.environ)
    env["UBSAN_OPTIONS"] = "print_stacktrace=1:halt_on_error=1:abort_on_error=1"
    if sys.platform == "darwin":
        env["ASAN_OPTIONS"] = "detect_leaks=0:halt_on_error=1:abort_on_error=1"
    else:
        env["ASAN_OPTIONS"] = "halt_on_error=1:abort_on_error=1"
    return env


def _check_no_sanitizer_stderr(stderr_bytes: bytes, label: str) -> None:
    err_txt = stderr_bytes.decode("utf-8", errors="replace")
    for marker in ("AddressSanitizer", "UndefinedBehaviorSanitizer", "runtime error:"):
        if marker in err_txt:
            raise RuntimeError(f"Sanitizer error ({marker}) in {label}:\n{err_txt}")


def run_c_encode_batch(binary: Path, vocab_path: Path, strings: list[str], tmpdir: Path) -> list[list[int]]:
    """Encode a list of Python strings in C via --encode-batch (preserving NUL bytes & empty strings)."""
    batch_file = tmpdir / "batch_in.bin"
    with open(batch_file, "wb") as f:
        for s in strings:
            raw = s.encode("utf-8")
            f.write(struct.pack("<I", len(raw)))
            f.write(raw)

    proc = subprocess.run(
        [str(binary), "--encode-batch", str(batch_file), "--vocab", str(vocab_path)],
        capture_output=True,
        text=False,
        env=_sanitizer_env(),
        check=False,
    )
    _check_no_sanitizer_stderr(proc.stderr, f"{binary.name} --encode-batch")
    if proc.returncode != 0:
        raise RuntimeError(
            f"C --encode-batch failed (rc={proc.returncode}):\n"
            f"STDERR:\n{proc.stderr.decode('utf-8', errors='replace')}"
        )
    if b"\r\n" in proc.stdout:
        raise RuntimeError(f"Unexpected CRLF in {binary.name} --encode-batch stdout")

    lines = proc.stdout.decode("utf-8", errors="strict").split("\n")
    if lines and lines[-1] == "":
        lines = lines[:-1]
    if len(lines) != len(strings):
        raise RuntimeError(f"Expected {len(strings)} output lines, got {len(lines)}")

    out: list[list[int]] = []
    for line in lines:
        line_s = line.strip()
        if not line_s:
            out.append([])
        else:
            out.append([int(x) for x in line_s.split(",")])
    return out


def build_rich_test_tokenizer(real_chunks: list[str], generated_sample: list[str], vocab_size: int = 2048) -> Tokenizer:
    """Train a BPE tokenizer covering multilingual, emoji, LaTeX, code, and real project text."""
    train_docs = list(real_chunks[:150]) + [s for s in generated_sample[:400] if "\x00" not in s]
    return Tokenizer.train(train_docs, vocab_size=vocab_size)


def measure_encode_speed_mbs(binary: Path, vocab_path: Path, corpus_bytes: bytes, tmpdir: Path, runs: int = 5) -> dict[str, float]:
    text_file = tmpdir / "speed_corpus.txt"
    text_file.write_bytes(corpus_bytes)

    mbs_list: list[float] = []
    ms_list: list[float] = []
    tokens_out = 0
    for _ in range(runs):
        proc = subprocess.run(
            [
                str(binary),
                "--encode-only",
                "--vocab",
                str(vocab_path),
                "--text-file",
                str(text_file),
                "--bench",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        for line in proc.stderr.splitlines():
            if line.startswith("ENCODE "):
                kv = dict(item.split("=", 1) for item in line.split()[1:])
                tokens_out = int(kv["tokens"])
                ms_list.append(float(kv["ms"]))
                mbs_list.append(float(kv["mb_s"]))
                break
        else:
            raise RuntimeError(f"Missing ENCODE bench line in stderr: {proc.stderr!r}")

    return {
        "bytes": len(corpus_bytes),
        "mb_1e6": round(len(corpus_bytes) / 1e6, 3),
        "tokens": tokens_out,
        "runs": runs,
        "mb_s_median": round(statistics.median(mbs_list), 2),
        "mb_s_mean": round(statistics.mean(mbs_list), 2),
        "mb_s_min_worst": round(min(mbs_list), 2),
        "mb_s_max": round(max(mbs_list), 2),
        "ms_median": round(statistics.median(ms_list), 3),
        "ms_max": round(max(ms_list), 3),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Verify C BPE text encoder parity and speed.")
    ap.add_argument("--asan", action="store_true", help="Also run parity corpora under xlm_asan")
    ap.add_argument("--bin", type=Path, default=None, help="Path to primary xlm binary (default: runtime/xlm[.exe])")
    ap.add_argument("--asan-bin", type=Path, default=None, help="Path to ASan xlm binary (default: runtime/xlm_asan[.exe])")
    ap.add_argument("--skip-build", action="store_true", help="Use pre-built binary without invoking make/build_windows.bat")
    ap.add_argument("--parity-only", action="store_true", help="Skip 5 MB speed benchmark runs (parity + end-to-end only)")
    args = ap.parse_args()

    exe = ".exe" if sys.platform == "win32" else ""
    if not args.skip_build:
        if sys.platform == "win32":
            subprocess.run(
                ["cmd", "/c", str(RUNTIME_DIR / "build_windows.bat")],
                check=True,
                capture_output=True,
                text=True,
            )
        else:
            targets = ["all"] + (["asan"] if args.asan else [])
            subprocess.run(
                ["make", "-C", str(RUNTIME_DIR), *targets],
                check=True,
                capture_output=True,
                text=True,
            )
    xlm_bin = args.bin.resolve() if args.bin is not None else (RUNTIME_DIR / f"xlm{exe}")
    xlm_asan = args.asan_bin.resolve() if args.asan_bin is not None else (RUNTIME_DIR / f"xlm_asan{exe}")

    t1_strings = build_t1_fixtures()
    gen_2000 = build_generated_2000(seed=20261220)
    real_300 = build_real_chunks_300()

    tok_trained = build_rich_test_tokenizer(real_300, gen_2000, vocab_size=2048)
    tok_32k = make_synthetic_tokenizer(32768)

    with tempfile.TemporaryDirectory(prefix="xlm_enc_verify_") as td_str:
        td = Path(td_str)
        vocab_trained = export_vocab(tok_trained, td / "trained_2048.vocab")
        vocab_32k = export_vocab(tok_32k, td / "synth_32768.vocab")

        corpora = [
            ("a_t1_fixtures", t1_strings),
            ("b_generated_2000", gen_2000),
            ("c_real_chunks_300", real_300),
        ]

        parity_summary: dict[str, dict[str, int]] = {}
        for cname, cstrings in corpora:
            py_ids = [tok_trained.encode(s, allow_special=False) for s in cstrings]
            c_ids = run_c_encode_batch(xlm_bin, vocab_trained, cstrings, td)
            mismatches = 0
            total_toks = 0
            for idx, (p_seq, c_seq) in enumerate(zip(py_ids, c_ids)):
                total_toks += len(p_seq)
                if p_seq != c_seq:
                    mismatches += 1
                    if mismatches <= 3:
                        print(
                            f"MISMATCH in {cname}[{idx}]: str={cstrings[idx]!r}\n"
                            f"  py={p_seq[:30]}\n  c ={c_seq[:30]}",
                            file=sys.stderr,
                        )
            if mismatches != 0:
                raise AssertionError(f"{cname} had {mismatches} mismatches!")

            if args.asan:
                c_asan_ids = run_c_encode_batch(xlm_asan, vocab_trained, cstrings, td)
                if c_asan_ids != py_ids:
                    raise AssertionError(f"{cname} ASan output differed from Python!")

            # Also check 32k tokenizer on T1 fixtures to verify full-size 32k merge hash table
            if cname == "a_t1_fixtures":
                py_32k = [tok_32k.encode(s, allow_special=False) for s in cstrings]
                c_32k = run_c_encode_batch(xlm_bin, vocab_32k, cstrings, td)
                if py_32k != c_32k:
                    raise AssertionError("32k tokenizer mismatch on T1 fixtures!")

            parity_summary[cname] = {
                "strings": len(cstrings),
                "total_tokens": total_toks,
                "mismatches": mismatches,
            }

        # End-to-end model `--text` vs `--ids` inference check
        small_cfg = {
            "dim": 128,
            "n_layers": 2,
            "n_heads": 4,
            "ffn_dim": 256,
            "vocab_size": tok_trained.vocab_size,
            "max_seq": 256,
            "norm_eps": 1e-5,
            "rope_base": 10000.0,
        }
        w_small = make_random(seed=77, config=small_cfg)
        m_small = export_xlm(
            w_small,
            td / "small.xlm",
            quant="f32",
            vocab_sha256=sha256_file(vocab_trained),
        )
        prompt_text = "Hello café! हिन्दी 日本語 🚀 def f(x): return x + 123\n"
        prompt_ids_py = tok_trained.encode(prompt_text, allow_special=False)
        logits_text = td / "logits_text.bin"
        logits_ids = td / "logits_ids.bin"
        p_text = subprocess.run(
            [
                str(xlm_bin),
                str(m_small),
                "--vocab",
                str(vocab_trained),
                "--text",
                prompt_text,
                "--steps",
                "8",
                "--temp",
                "0.8",
                "--top-p",
                "0.9",
                "--seed",
                "42",
                "--dump-logits",
                str(logits_text),
            ],
            capture_output=True,
            check=True,
        )
        p_ids = subprocess.run(
            [
                str(xlm_bin),
                str(m_small),
                "--vocab",
                str(vocab_trained),
                "--ids",
                ",".join(map(str, prompt_ids_py)),
                "--steps",
                "8",
                "--temp",
                "0.8",
                "--top-p",
                "0.9",
                "--seed",
                "42",
                "--dump-logits",
                str(logits_ids),
            ],
            capture_output=True,
            check=True,
        )
        if p_text.stdout != p_ids.stdout or logits_text.read_bytes() != logits_ids.read_bytes():
            raise AssertionError("End-to-end --text and --ids outputs or logits differed!")

        if args.parity_only:
            report = {
                "unicode_version": "16.0.0",
                "binary": xlm_bin.name,
                "parity": parity_summary,
                "end_to_end_text_vs_ids_identical": True,
            }
            print(json.dumps(report, indent=2))
            return

        # 1. Cold-cache unrepeated corpus (every file and generated string included at most ONCE)
        unrepeated_parts: list[str] = []
        for rel in (
            "tokenizer/bpe.py",
            "tokenizer/test_bpe.py",
            "tokenizer/bench_bpe.py",
            "tokenizer/DECISIONS.md",
            "tokenizer/REPORT.md",
            "eval/bank.jsonl",
            "eval/score.py",
            "eval/verify_refs.py",
            "eval/test_score.py",
            "eval/DECISIONS.md",
            "eval/REPORT.md",
            "runtime/xlm.c",
            "runtime/bpe_encode.h",
            "runtime/simd_kernels.h",
            "runtime/sha256.h",
            "runtime/export.py",
            "runtime/test_runtime.py",
            "runtime/DECISIONS.md",
            "runtime/REPORT.md",
        ):
            p = REPO_ROOT / rel
            if p.exists():
                unrepeated_parts.append(p.read_text(encoding="utf-8"))
        unrepeated_parts.extend(s for s in gen_2000 if "\x00" not in s)
        cold_unrepeated_blob = "\n".join(unrepeated_parts).encode("utf-8")

        # 2. Multi-MB warm-cache corpus (~5 MB)
        repeats = max(1, (5_000_000 // len(cold_unrepeated_blob)) + 1)
        warm_5mb_blob = cold_unrepeated_blob * repeats

        speed_cold_trained = measure_encode_speed_mbs(
            xlm_bin, vocab_trained, cold_unrepeated_blob, td, runs=7
        )
        speed_cold_32k = measure_encode_speed_mbs(
            xlm_bin, vocab_32k, cold_unrepeated_blob, td, runs=7
        )
        speed_warm_trained = measure_encode_speed_mbs(
            xlm_bin, vocab_trained, warm_5mb_blob, td, runs=5
        )
        speed_warm_32k = measure_encode_speed_mbs(
            xlm_bin, vocab_32k, warm_5mb_blob, td, runs=5
        )

        report = {
            "unicode_version": "16.0.0",
            "parity": parity_summary,
            "end_to_end_text_vs_ids_identical": True,
            "speed_cold_unrepeated_trained_2048": speed_cold_trained,
            "speed_cold_unrepeated_full_32768": speed_cold_32k,
            "speed_warm_5mb_trained_2048": speed_warm_trained,
            "speed_warm_5mb_full_32768": speed_warm_32k,
        }
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
