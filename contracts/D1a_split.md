# Contract D1a: Splitting C1 between Antigravity (fetch) and Claude Code (process)

- **Status:** written 2026-12-20 at Himank's instruction to use both tools at once, dividing the work.
- **Relationship to D1:** this addendum amends **only ownership and the handoff point.** Every other rule in `contracts/D1_data.md` still applies to whoever does that part: network, budget, pinned files, stop conditions, steps, and tests.

## Part A: fetch (owner: Antigravity)

**Scope from D1:**
- the "Network rules" section;
- the "Download budget" section;
- the "Pinned files" table;
- OpenStax download, plus the per-book license lookup from the OpenStax catalog;
- the entire "Stack-Edu code content" section, including the license listing, the filter, the ordering, the fetch, the **2,000-file timing gate**, and the `AWAITING_GO: stack_edu_bulk` stop;
- the matching stop-and-report conditions: TLS errors, size or SHA-256 mismatches, going over the cap, and unexpected `license_type` values.

**Part A writes only these paths:**
- `data/fetch/`: its code;
- `data/raw/`: its outputs (layout below);
- `data/logs/fetch_*.log`;
- `data/FETCH_REPORT.md` and `data/FETCH_DECISIONS.md`.

It writes nothing else, including anything under `data/pipeline/`, `data/clean/`, `data/val_ids/`, `data/REPORT.md`, `data/DECISIONS.md`, and `data/MANIFEST.json`.

**Output layout, which is the handoff contract:**
- `data/raw/<source>/<basename of the pinned path>` holds the parquet files. `<source>` is one of `fineweb_edu`, `cosmopedia_v2`, `finemath`, `wikipedia`, or `stack_edu_ids`.
- `data/raw/<source>/VERIFIED.json` is a list of `{"dataset", "revision", "path", "file", "bytes", "sha256"}`, written only after the file's size and SHA-256 both match.
- `data/raw/openstax/books/<stem>.txt` holds the 76 books. Alongside it:
  - `data/raw/openstax/licenses.json` maps each `<stem>` to `{"title", "license"}`, with `"unknown"` when a book has no match;
  - `data/raw/openstax/VERIFIED.json` uses the same schema as above, with the LFS SHA-256 values.
- `data/raw/stack_edu/content/part-NNNNN.jsonl.gz` holds the fetched code. Each line is `{"blob_id", "path", "repo", "license_type", "text", "replacements"}`, where `path` and `repo` come from the ID file when those columns exist and are `null` otherwise. The lines are written in fetch order, so sorted by `sha256(blob_id)`.
- `data/raw/stack_edu/FETCH_STATE.json` records `{"status": "AWAITING_GO" | "DONE", "files_kept_total", "files_fetched", "misses", "decoded_bytes", "rate_files_per_s", "rate_mb_per_s", "eta_s"}`.
- `data/raw/DOWNLOAD_LEDGER.jsonl` has one line per transfer: `{"url", "bytes", "ok", "retry", "running_total"}`.
- `data/raw/<source>/DONE` is an empty marker, written when everything for that source is complete and verified.

**Gate:** after the first 2,000 Stack-Edu files, Part A writes the rate, the miss rate, and the ETA into `data/FETCH_REPORT.md`, sets `FETCH_STATE.status = "AWAITING_GO"`, and **stops**. It finishes the pinned parquet files and OpenStax first, or in parallel, so the pause only holds up the code fetch.

## Part B: process (owner: Claude Code)

**Scope from D1:**
- the "Documents" section;
- pipeline steps 1–7;
- the "Long-running behavior" section for the processing steps;
- the 3 tests;
- the cleaning, validation-split, and minimum-size stop conditions;
- `data/REPORT.md`, `data/DECISIONS.md`, and `data/MANIFEST.json`.

**Part B writes only these paths:**
- `data/pipeline/` and `data/test_pipeline.py`;
- `data/clean/` and `data/val_ids/`;
- `data/logs/process_*.log`;
- `data/REPORT.md`, `data/DECISIONS.md`, and `data/MANIFEST.json`.

**Part B reads `data/raw/` only.** It processes a source only once that source's `DONE` marker exists, and it never modifies anything under `data/raw/`.

## Done means

- **Part A:** every source in `data/raw/` has a `DONE` marker, the Stack-Edu bulk fetch has finished after the go, and `FETCH_REPORT.md` is complete.
- **Part B:** D1's "Done means" holds for steps 1–7, and the manifest includes Part A's verification records.
