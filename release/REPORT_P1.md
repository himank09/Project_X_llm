# REPORT P1: one-command post-training report

Contract: `contracts/P1_post_train_report.md`. Decisions: `release/DECISIONS.md` → `## P1` (P1-D1 to P1-D11).
Files: `release/post_train_report.py` (tool), `release/test_post_train_report.py` (tests), this report, and the P1
section of DECISIONS.md. Finished 2026-12-21 14:11 IST.

## Command

The step-100 run below, from the repo root. It ran outside Antigravity's sandbox, because MLX needs a visible Metal
device (P1-D9):

```
.venv/bin/python -m release.post_train_report --run runs/lr_sweep/lr_4.00e-04_s0 --snapshot step_0000100 \
    --tokenizer data/shards/tokenizer.json \
    --out <scratch>/p1_step100 --q4-min-cosine 0.0 --threads 2
```

- Wall time 55.1 s: export 28 s, then RSS and speed for 3 formats.
- At release, run the same thing with `--run runs/<final run> --snapshot best`.
- To use the D24 bar: measure with `--q4-min-cosine 0.0` (as here), then apply D24 to the reported q4 numbers. If you
  pass the real bar instead and q4 misses it, export_model fails the whole export and the tool reports nothing, not
  even f32 or q8. That failure is correct, but it isn't useful.

## Test output

`.venv/bin/python -m unittest -v release.test_post_train_report` on the final code, unsandboxed, 14:10–14:11 IST:

```
test_report (release.test_post_train_report.EndToEnd.test_report) ...
[e2e] report CLI took 54.3s
ok
test_run_dir_untouched (release.test_post_train_report.EndToEnd.test_run_dir_untouched) ... ok
test_existing_out (release.test_post_train_report.FailClosed.test_existing_out) ... ok
test_export_failure_stops (release.test_post_train_report.FailClosed.test_export_failure_stops) ... ok
test_missing_snapshot (release.test_post_train_report.FailClosed.test_missing_snapshot) ... ok
test_out_inside_run (release.test_post_train_report.FailClosed.test_out_inside_run) ... ok
test_q4_without_threshold (release.test_post_train_report.FailClosed.test_q4_without_threshold) ... ok
test_parse_bench (release.test_post_train_report.Parsers.test_parse_bench) ... ok
test_parse_parity (release.test_post_train_report.Parsers.test_parse_parity) ... ok

----------------------------------------------------------------------
Ran 9 tests in 55.019s

OK
```

That's 9 of 9 passing in 55.0 s, under the 3-minute cap. Contract coverage:
- **End to end** with q4 at `--q4-min-cosine 0.0` and `--threads 2`. Checked:
  - JSON and MD exist, with 3 formats.
  - Sizes equal `stat` on disk.
  - All 6 RSS values fall in (0, 1024) MiB.
  - tok/s is above 0.
  - Parity equals the manifest's values.
  - Hardware fields are non-empty.
  - The q4 "no acceptance bar" gate line and the flags column are present.
  - Every entry in the run dir has the same size and mtime before and after.
- **Fail-closed:** an existing `--out`, a missing snapshot (in a fake run and the real one), a bad `--tokenizer`
  (asserts exit 1 is the export's own code and the stderr tail shows `JSONDecodeError` from `Tokenizer.load`), q4
  without a threshold, and `--out` inside `--run`.
- **Parser tests:** 6 bad parity cases and 9 bad BENCH/ids cases, all refused.

Earlier rounds: 6 of 6 in 71.5 s before the review fixes, and 9 of 9 in 58.4 s before a final one-line change to the
timeout path.

## Produced `post_train_report.md` (step 100, verbatim)

````markdown
# Post-training report: step_0000100

Hardware: Apple M6, 12 cores, 32.0 GiB RAM, macOS 27.3 (Darwin arm64). Snapshot: `runs/lr_sweep/lr_4.00e-04_s0` / `step_0000100` (SHA-256 `8dca25f7aa4cfb4b3fc8590fd295cec843f85d6f8f04eb9d5a5cba5cf1d948bb`, sidecar). Threads: 2. Measured 2026-12-21T14:08:02+05:30; 1-min load average 2.01 at start, 3.37 after export, 3.57 at end.

> **Machine was busy at start (1-min load 2.01 >= 1.0).** Other work was using the CPU, so decode and first-token speeds may be lower than on an idle machine. Don't use these speed numbers as release numbers.

| Format | Size (MiB) | Peak RSS short (MiB) | Peak RSS ctx1000 (MiB) | Decode tok/s | First-token ms (64-tok prompt) | Top-1 agreement vs fp32 | Min cosine vs fp32 | Max abs logit diff | Greedy / chat = MLX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| f32 | 420.07 | 426.55 | 494.06 | 110.70 (101.37–116.30) | 452.0 (419.8–513.8) | 1.0000 | 1.000000 | 2.29e-05 | yes / yes |
| q8 | 111.64 | 118.09 | 185.61 | 222.92 (212.64–223.47) | 231.0 (230.2–231.3) | 0.9925 | 0.999953 | 8.52e-02 | yes / yes |
| q4 | 59.14 | 65.59 | 133.12 | 200.79 (198.75–203.15) | 254.4 (251.1–313.2) | 0.9738 | 0.994060 | 1.32e+00 | yes / **no** |

Gates:
- f32: passed export's gate (max abs diff <= 0.002, top-1 agreement 1.0, greedy and chat match MLX)
- q8: passed export's gate (min cosine >= 0.999)
- q4: **no acceptance bar applied** (--q4-min-cosine 0.0); these q4 numbers are a reading, not an acceptance

Decode tok/s and first-token ms: median (min–max) of 5 runs, 64-token prompt, 64 steps (decode at positions 64–127, so short context), warm page cache. First-token ms is the time from the first prompt token to the first generated token (prefill of the 64-token prompt); it excludes process start and model load. Peak RSS: `/usr/bin/time`, 1-token run and 1000-token context. Top-1 agreement, min cosine, max abs logit diff, and greedy/chat match are export_model's parity numbers against MLX fp32 over 1068 probe positions (longest probe 1024 tokens). They measure fidelity to fp32, not task accuracy on an eval set.
````

## Observations (not verdicts)

- **Repeatable:** parity is identical across the two step-100 runs, and matches PROJECT_NOTES D38 (q8 0.999953, q4
  0.994060). Peak RSS moved by at most 0.01 MiB between runs. q8 and q4 RSS on trained weights (118.09 / 185.61 and
  65.59 / 133.12 MiB) are within 0.1 MiB of the card's random-weight macOS row (118.17 / 185.67 and 65.69 /
  133.20 MiB).
- **Not repeatable: speed.** The first step-100 run (14:00 IST, load 4.06 after export) and the one above (14:08 IST)
  differed:
  - q4 decode median: 149.30 vs 200.79 tok/s
  - q4 first-token median: 382.3 vs 254.4 ms
  - q4 worst run in the first pass: 118.89 tok/s, against a median of 149.30

  m110 was training during both runs. These speeds describe a shared machine and are not model-card numbers. The MD
  warns about this on its own (P1-D7).
- **q4 chat parity is false:** in the step-100 q4 export, `chat_matches_mlx` is false. The runtime's greedy chat
  output differs from MLX within 16 tokens on at least one of export_model's two chat probes. Plain greedy matches.
  export_model doesn't gate q4 on this. It's shown in the table so it can't be missed when D24 is decided.
- **q4 is not faster than q8 here:** q4 decode was slower than q8 in both runs at `--threads 2` (200.79 vs 222.92 in
  the second). The q4 kernel may be the bottleneck at low thread counts, or this may be load. It's worth one idle-machine
  run at the card's thread count before the card says anything about q4 speed.

## What is not measured

- **Other machines:** this tool measures only the machine it runs on: here an Apple M6 (arm64, macOS 27.3, 12
  logical cores, 32 GiB). Linux x86-64 and Windows x86-64 numbers come from CI (`runtime/rss_check.py` on random
  weights, as in the card). The tool refuses to run on Windows or any OS other than macOS and Linux.
- **Release speed:** release-quality speed needs an idle machine. Every speed number in this report was taken next to
  a live training run.
- **Long-context decode:** decode speed is measured at positions 64–127 only. ctx1000 is measured for memory, not for
  speed.
- **Task accuracy:** "Top-1 agreement" and "min cosine" measure fidelity to MLX fp32 on export_model's 1,068 probe
  positions. They are not accuracy on an eval set. The q8-vs-q4 quality decision (D24) needs C9 eval-bank numbers
  on the final weights.
- **First-token latency** excludes process start and model load. Those are in the JSON as `load_init_ms`: median
  0.5–7.8 ms per format here, with a warm page cache. A cold-cache start isn't measured.
- **Thread count during export:** export_model's own runtime calls ran at the runtime default of 8 threads, with the
  export niced to 19 (P1-D1).

## Leftovers

- `<scratch>` is `<agent scratch dir>`. It holds
  the step-100 output (591 MB, mostly the three `.xlm` files) and the run and test logs. It's safe to delete.
- `release/__pycache__/` was created by running the tests.
