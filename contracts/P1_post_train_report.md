# Contract P1: one-command post-training report (feeds the model card and release)

Owner: Antigravity agent. Reviewer: Rook. Status: started 2026-12-21.

## Why
When pretraining (C6) and fine-tuning (C8) finish, the model card needs numbers measured on the **final trained**
weights, not random ones: export sizes, peak memory, decode speed, and q8/q4 accuracy against f32. Each must name the
hardware it was measured on (MODEL_CARD.md, "Measured resource use"). Today that's four manual steps. This makes it one
command, built and tested now on a real early snapshot, so the finish is fast and repeatable.

## Files you own (create only these)
`release/post_train_report.py`, `release/test_post_train_report.py`, and a `## P1` section appended to
`release/DECISIONS.md`, plus `release/REPORT_P1.md`. **Do not edit** any other file in `release/` (R1 is accepted).

## Off limits
Everything outside those files, especially:
- `export/`, `runtime/`, `train/`, `model/`, `evaluate/`, `data/`, `eval/`, `MODEL_CARD.md`, the root docs.
- **`runs/m110/`: never read, write, or lock anything there.** The live training run is writing it.
- No git. Never read `~/.ssh`, `.env*`, or any key or credential file. No network.
- Don't run anything that competes heavily with the live training run for CPU: use `--threads 2` for runtime calls,
  and keep the full test suite under 3 minutes.

## What to build
`python -m release.post_train_report --run <run dir> --snapshot <name|best> --tokenizer <tokenizer.json>
--out <dir> [--q4-min-cosine X] [--threads N]`

1. **Export by calling the existing tool, not reimplementing it.**
   - Run `python -m export.export_model` as a subprocess, with `--quant f32,q8` or with q4 added when `--q4-min-cosine`
     is given. Read `export/export_model.py` for its options and output layout.
   - If export fails, stop with its exit code and its stderr tail. Never continue on a partial export.
2. **Memory:** run `runtime/rss_check.py`'s measurement on each exported `.xlm`, short and 1000-token context.
   - Reuse it by import or subprocess, but it builds random models today, so add a minimal path for an existing file.
   - The preferred way is a subprocess call of the runtime under `/usr/bin/time`, using the same two cases and the same
     parsing as `rss_check.peak_kib` (import that function).
   - Do not edit `rss_check.py`.
3. **Speed:** run the runtime with `--bench` and a fixed prompt of 64 token ids, 64 steps, `--threads N` (default 4).
   - Record decode tokens/s and first-token latency, as the median of 5 runs, plus the min and max.
4. **Accuracy:** take the q8 and q4 accuracy numbers from export_model's own parity output.
   - Use max abs diff, top-1 agreement, and min cosine.
   - Don't recompute them. Parse what it reports, and fail closed if they're missing.
5. **Hardware:** record `platform.machine()`, `platform.system()`, and `platform.mac_ver()` or the OS release.
   - Record the CPU brand string (`sysctl -n machdep.cpu.brand_string` on macOS, `/proc/cpuinfo` on Linux), the core
     count, and total RAM.
6. **Outputs:**
   - `<out>/post_train_report.json`: every number, plus the run dir, the snapshot name, and its SHA-256 (from the
     snapshot's `.sha256` file if present, else computed), and the hardware.
   - `<out>/post_train_report.md`: a short table per format (size, peak RSS short/ctx1000, decode tok/s, first-token
     ms, top-1, min cosine) with a header line naming the hardware and snapshot.
   - Refuse if `<out>` already exists.

## Tests (unittest, under 3 minutes total)
- **End to end** on the real early snapshot `runs/lr_sweep/lr_4.00e-04_s0`, snapshot `step_0000100`, with tokenizer
  `data/shards/tokenizer.json`.
  - Read-only use of that run dir; write only to a temp dir.
  - Assert: JSON and MD exist; three formats when q4 is requested with `--q4-min-cosine 0.0`; sizes match the files on
    disk; every RSS is positive and under 1024 MiB; tokens/s is positive; the hardware fields are non-empty.
  - Skip with a stated reason if the snapshot or tokenizer is absent.
- **Fail-closed cases:** an existing `--out`; a missing snapshot; an export subprocess failing (simulate with a bad
  `--tokenizer`); q4 requested without `--q4-min-cosine` (must refuse, matching export_model's own rule).

## Report
`release/REPORT_P1.md`: the exact command, test output, the produced `post_train_report.md` from the step-100 run
verbatim, and what is not measured (x86 numbers come from CI; this tool measures the machine it runs on).
Log decisions in `release/DECISIONS.md` under `## P1`. Stop when done.
