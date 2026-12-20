"""Reproducible benchmark for Contract T1 (`tokenizer/bpe.py`).

Measures on this Mac (no estimates):
  - Training time for vocab_size = 8,192 (8k) and 32,768 (32k) on a 10.00 MiB
    (10,485,760 UTF-8 bytes) on-disk text sample from pure Python 3.14 stdlib
    `.py` files (excluding `site-packages/`, shuffled deterministically with
    seed 20261219 so train and held-out splits share the same distribution).
  - Encode throughput in MB/s:
      * cold cache on held-out files;
      * steady-state warm cache (warmed on disjoint training docs, then timed
        on unseen held-out files — never re-encoding the same files);
      * unfiltered per-file worst case AND >= 4 KiB per-file worst case (with
        excluded small-file count reported explicitly);
      * adversarial cold-cache worst cases (digits, random ASCII, 100 KB runs).
  - Compression in bytes per token on held-out pure stdlib `.py` files,
    held-out English prose (`/usr/share/doc/postfix`), and adversarial inputs.
  - Exact round-trip verification on every evaluated document.

Run with:
    .venv/bin/python -m tokenizer.bench_bpe
"""

from __future__ import annotations

import json
import pathlib
import random
import statistics
import sysconfig
import tempfile
import time

from tokenizer.bpe import Tokenizer

TARGET_TRAIN_BYTES = 10 * 1024 * 1024  # 10.00 MiB = 10,485,760 bytes
TARGET_HOLDOUT_BYTES = 2 * 1024 * 1024  # 2.00 MiB disjoint held-out stdlib
SHUFFLE_SEED = 20261219
TIMING_MIN_BYTES = 4096


def load_stdlib_splits() -> tuple[list[str], list[tuple[str, str]]]:
    """Deterministically load a 10 MiB train split and disjoint 2 MiB held-out split
    from pure Python 3.14 stdlib `.py` files (strictly excluding `site-packages`).
    """
    stdlib_dir = pathlib.Path(sysconfig.get_path("stdlib"))
    py_files = sorted(
        (
            p
            for p in stdlib_dir.rglob("*.py")
            if p.is_file() and "site-packages" not in p.relative_to(stdlib_dir).parts
        ),
        key=lambda p: str(p.relative_to(stdlib_dir)),
    )

    # Fixed-seed shuffle so train and held-out sample the same stdlib distribution
    rng = random.Random(SHUFFLE_SEED)
    rng.shuffle(py_files)

    train_docs: list[str] = []
    train_bytes = 0
    holdout_docs: list[tuple[str, str]] = []
    holdout_bytes = 0

    for path in py_files:
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        raw_len = len(text.encode("utf-8"))
        if raw_len == 0:
            continue

        rel = str(path.relative_to(stdlib_dir))
        if train_bytes < TARGET_TRAIN_BYTES:
            remaining = TARGET_TRAIN_BYTES - train_bytes
            if raw_len <= remaining:
                train_docs.append(text)
                train_bytes += raw_len
            else:
                # Truncate cleanly on a UTF-8 character boundary to hit exact target size
                trimmed = text.encode("utf-8")[:remaining].decode("utf-8", errors="ignore")
                train_docs.append(trimmed)
                train_bytes += len(trimmed.encode("utf-8"))
        elif holdout_bytes < TARGET_HOLDOUT_BYTES:
            holdout_docs.append((rel, text))
            holdout_bytes += raw_len
        else:
            break

    return train_docs, holdout_docs


def load_postfix_prose() -> list[tuple[str, str]]:
    """Load plain-text English documentation from /usr/share/doc/postfix."""
    doc_dir = pathlib.Path("/usr/share/doc/postfix")
    if not doc_dir.exists():
        return []
    docs: list[tuple[str, str]] = []
    for path in sorted(doc_dir.iterdir()):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if len(text.encode("utf-8")) > 0:
            docs.append((path.name, text))
    return docs


def build_adversarial_cases() -> list[tuple[str, str]]:
    """Stress inputs designed to expose worst-case throughput and compression."""
    rng = random.Random(SHUFFLE_SEED)
    ascii_pool = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%^&*()"
    return [
        ("digits_100KB", "".join(rng.choice("0123456789") for _ in range(100_000))),
        (
            "random_ascii_100KB",
            "".join(rng.choice(ascii_pool) for _ in range(100_000)),
        ),
        ("long_cjk_run_100KB", "日本語漢字中文測試" * 4_200),
        ("long_emoji_run_100KB", "🚀🔥⚡🧪📐💻🐍🎯" * 3_200),
        ("long_punct_run_100KB", "=+*/!@#$%^&*()_-" * 6_250),
    ]


def measure_eval_set(
    tok: Tokenizer,
    docs: list[tuple[str, str]],
    *,
    warmup_docs: list[str] | None = None,
) -> dict:
    """Measure throughput (MB/s), compression (bytes/token), and worst cases.

    If `warmup_docs` is None, clears the encode cache before timing (cold).
    If `warmup_docs` is provided, clears the cache and warms it on those disjoint
    documents before timing `docs` (honest steady-state unseen-document throughput).
    """
    tok._encode_cache.clear()
    if warmup_docs is not None:
        for wdoc in warmup_docs:
            tok.encode(wdoc)

    total_bytes = 0
    total_tokens = 0
    total_time = 0.0
    all_doc_mb_s: list[tuple[float, str, int]] = []
    filtered_doc_mb_s: list[tuple[float, str, int]] = []
    per_doc_bpt: list[tuple[float, str, int, int]] = []
    small_file_count = 0

    for name, text in docs:
        n_bytes = len(text.encode("utf-8"))
        t0 = time.perf_counter()
        ids = tok.encode(text)
        dt = time.perf_counter() - t0

        # Verify exact round-trip on every evaluated document
        assert tok.decode(ids) == text, f"Round-trip failed on {name}"

        n_toks = len(ids)
        total_bytes += n_bytes
        total_tokens += n_toks
        total_time += dt

        if dt > 0:
            mb_s = (n_bytes / 1e6) / dt
            all_doc_mb_s.append((mb_s, name, n_bytes))
            if n_bytes >= TIMING_MIN_BYTES:
                filtered_doc_mb_s.append((mb_s, name, n_bytes))
            else:
                small_file_count += 1
        if n_toks > 0:
            per_doc_bpt.append((n_bytes / n_toks, name, n_bytes, n_toks))

    avg_mb_s = (total_bytes / 1e6) / total_time if total_time > 0 else 0.0
    avg_bpt = total_bytes / total_tokens if total_tokens > 0 else 0.0

    worst_tp_all = min(all_doc_mb_s, key=lambda x: x[0]) if all_doc_mb_s else None
    worst_tp_ge4k = min(filtered_doc_mb_s, key=lambda x: x[0]) if filtered_doc_mb_s else None
    worst_bpt = min(per_doc_bpt, key=lambda x: x[0]) if per_doc_bpt else None
    best_bpt = max(per_doc_bpt, key=lambda x: x[0]) if per_doc_bpt else None

    return {
        "docs": len(docs),
        "small_files_under_4kb": small_file_count,
        "total_bytes": total_bytes,
        "total_tokens": total_tokens,
        "total_time_s": total_time,
        "avg_mb_s": avg_mb_s,
        "avg_bpt": avg_bpt,
        "worst_tp_all": worst_tp_all,
        "worst_tp_ge4k": worst_tp_ge4k,
        "worst_bpt": worst_bpt,
        "best_bpt": best_bpt,
    }


def _fmt_tp(entry: tuple[float, str, int] | None) -> str:
    if entry is None:
        return "n/a"
    return f"{entry[0]:.2f} MB/s on {entry[1]} ({entry[2]:,} B)"


def _fmt_bpt(entry: tuple[float, str, int, int] | None) -> str:
    if entry is None:
        return "n/a"
    return f"{entry[0]:.2f} B/tok on {entry[1]} ({entry[2]:,} B -> {entry[3]:,} toks)"


def main() -> None:
    train_docs, holdout_stdlib = load_stdlib_splits()
    holdout_prose = load_postfix_prose()
    adversarial = build_adversarial_cases()
    warmup_slice = train_docs[:200]  # Disjoint from both held-out sets

    train_bytes = sum(len(d.encode("utf-8")) for d in train_docs)
    print(
        f"Train corpus (pure stdlib, no site-packages): {len(train_docs)} .py files, "
        f"{train_bytes:,} bytes ({train_bytes / (1024 * 1024):.2f} MiB, {train_bytes / 1e6:.2f} MB)"
    )
    print(
        f"Held-out pure stdlib: {len(holdout_stdlib)} files, "
        f"{sum(len(t.encode('utf-8')) for _, t in holdout_stdlib):,} bytes"
    )
    print(
        f"Held-out prose (/usr/share/doc/postfix): {len(holdout_prose)} files, "
        f"{sum(len(t.encode('utf-8')) for _, t in holdout_prose):,} bytes"
    )
    print()

    results = {}

    for label, vocab_size in [("8k", 8192), ("32k", 32768)]:
        print(f"=== Training {label} (vocab_size={vocab_size}) x3 symmetric silent runs ===")
        train_times: list[float] = []
        tok: Tokenizer | None = None
        for run in range(1, 4):
            t0 = time.perf_counter()
            tok = Tokenizer.train(train_docs, vocab_size=vocab_size, verbose=False)
            dt = time.perf_counter() - t0
            train_times.append(dt)
            print(
                f"  Run {run}: {dt:.3f}s (vocab_size={tok.vocab_size}, merges={len(tok._merges)})"
            )

        assert tok is not None

        # Measure save/load time & JSON file size
        with tempfile.TemporaryDirectory() as tmpdir:
            save_path = pathlib.Path(tmpdir) / f"tok_{label}.json"
            t0 = time.perf_counter()
            tok.save(str(save_path))
            save_s = time.perf_counter() - t0
            json_bytes = save_path.stat().st_size

            t0 = time.perf_counter()
            reloaded = Tokenizer.load(str(save_path))
            load_s = time.perf_counter() - t0
            assert reloaded.vocab_size == tok.vocab_size

        # Held-out pure stdlib: cold cache, then steady-state warm (warmed on disjoint train slice)
        stdlib_cold = measure_eval_set(tok, holdout_stdlib, warmup_docs=None)
        stdlib_warm = measure_eval_set(tok, holdout_stdlib, warmup_docs=warmup_slice)

        # Held-out English prose: cold cache, then steady-state warm (warmed on disjoint train slice)
        prose_cold = measure_eval_set(tok, holdout_prose, warmup_docs=None)
        prose_warm = measure_eval_set(tok, holdout_prose, warmup_docs=warmup_slice)

        # Adversarial cases (each measured cold to expose true worst case)
        adv_results = []
        for name, text in adversarial:
            tok._encode_cache.clear()
            n_bytes = len(text.encode("utf-8"))
            t0 = time.perf_counter()
            ids = tok.encode(text)
            dt = time.perf_counter() - t0
            assert tok.decode(ids) == text
            adv_results.append(
                {
                    "name": name,
                    "bytes": n_bytes,
                    "tokens": len(ids),
                    "time_s": dt,
                    "mb_s": (n_bytes / 1e6) / dt if dt > 0 else 0.0,
                    "bpt": n_bytes / len(ids) if ids else 0.0,
                }
            )

        results[label] = {
            "vocab_size": tok.vocab_size,
            "merges": len(tok._merges),
            "train_times_s": train_times,
            "train_mean_s": statistics.mean(train_times),
            "train_worst_s": max(train_times),
            "save_s": save_s,
            "load_s": load_s,
            "json_bytes": json_bytes,
            "stdlib_cold": stdlib_cold,
            "stdlib_warm": stdlib_warm,
            "prose_cold": prose_cold,
            "prose_warm": prose_warm,
            "adversarial": adv_results,
        }

        print(
            f"  Summary {label}: train mean={statistics.mean(train_times):.2f}s "
            f"(worst={max(train_times):.2f}s) | JSON={json_bytes/1024:.1f} KB "
            f"(save={save_s*1000:.1f}ms, load={load_s*1000:.1f}ms)"
        )
        print(
            f"    Held-out stdlib (cold): {stdlib_cold['avg_mb_s']:.2f} MB/s | "
            f"worst >=4KB: {_fmt_tp(stdlib_cold['worst_tp_ge4k'])} "
            f"(unfiltered worst: {_fmt_tp(stdlib_cold['worst_tp_all'])}; "
            f"{stdlib_cold['small_files_under_4kb']}/{stdlib_cold['docs']} files <4KB)"
        )
        print(
            f"    Held-out stdlib (warm, disjoint): {stdlib_warm['avg_mb_s']:.2f} MB/s | "
            f"worst >=4KB: {_fmt_tp(stdlib_warm['worst_tp_ge4k'])} | "
            f"compression: {stdlib_cold['avg_bpt']:.2f} B/tok "
            f"(worst: {_fmt_bpt(stdlib_cold['worst_bpt'])})"
        )
        if holdout_prose:
            print(
                f"    Held-out prose  (cold): {prose_cold['avg_mb_s']:.2f} MB/s | "
                f"worst >=4KB: {_fmt_tp(prose_cold['worst_tp_ge4k'])} "
                f"(unfiltered worst: {_fmt_tp(prose_cold['worst_tp_all'])}; "
                f"{prose_cold['small_files_under_4kb']}/{prose_cold['docs']} files <4KB)"
            )
            print(
                f"    Held-out prose  (warm, disjoint): {prose_warm['avg_mb_s']:.2f} MB/s | "
                f"worst >=4KB: {_fmt_tp(prose_warm['worst_tp_ge4k'])} | "
                f"compression: {prose_cold['avg_bpt']:.2f} B/tok "
                f"(worst: {_fmt_bpt(prose_cold['worst_bpt'])})"
            )
        print("    Adversarial (cold):")
        for item in adv_results:
            print(
                f"      {item['name']:22s}: {item['mb_s']:6.2f} MB/s | "
                f"{item['bpt']:4.2f} B/tok ({item['bytes']:,} B -> {item['tokens']:,} toks)"
            )
        print()

    print("JSON_SUMMARY_START")
    print(json.dumps(results, indent=2))
    print("JSON_SUMMARY_END")


if __name__ == "__main__":
    main()
