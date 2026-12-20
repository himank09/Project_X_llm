# Contract D1: Data pipeline (chunk C1)

- **Owner:** Antigravity
- **Folder:** `data/` (the only folder this chunk may write to)
- **Status:** **confirmed 2026-12-20 12:27 IST.** Cap 10 GB (D10); pre-flight done. Ready for Himank to start in the Antigravity app.
- **Approved inputs:** D7 (mix), D8 (code from Stack-Edu Python), and D9 (non-commercial text accepted). Details are in `proposals/stage1_data.md`.
- **Read-only references:** `proposals/stage1_data.md`, `eval/bank.jsonl` (all 160 eval items), and `.venv/bin/python` (numpy, plus pyarrow after pre-flight).
- **Off limits:**
  - writing outside `data/`;
  - installing packages;
  - downloads not listed in this contract;
  - disabling TLS verification;
  - the shared docs (`PROJECT_NOTES.md`, `CHANGELOG.md`, `FILE_INDEX.md`). Report in `data/REPORT.md` instead.

## Pre-flight (done by Claude Code, 2026-12-20)

1. Installed `pyarrow==26.0.1` into `.venv` only (`--exclude-newer 2026-12-13`, a 35.6 MB download). It's pinned in `requirements.txt` and passed a parquet write/read round-trip.
2. Cap set to 10 GB (D10), and the contract is marked confirmed.

## Network rules

- **TLS:** the venv's Python has no CA bundle. Every HTTPS call uses `ssl.create_default_context(cafile="/etc/ssl/cert.pem")`. This was verified on 2026-12-20 to work for huggingface.co and the Software Heritage S3 bucket. Never disable verification. If a TLS error occurs, stop and report it.
- **Hugging Face files:** fetch from `https://huggingface.co/datasets/{dataset}/resolve/{revision}/{path}`, always at the pinned revision below, never `main`.
- **Downloads are resumable and verified:**
  - Downloads resume with HTTP `Range`.
  - After each download, check the size and SHA-256 against the table below. On a mismatch, delete the partial file, retry once, then stop and report.
- **Retries:** at most 3, with exponential backoff, and every retry is logged.

## Download budget

**Hard cap: 10 GB (10,000,000,000 bytes)** in total bytes transferred. Set by Himank on 2026-12-20 (D10). Before every download, check that the running total plus the next file stays at or below the cap. If it wouldn't, stop and report; never skip a source to fit.

The pinned file list below totals **8.66 GB of parquet**. Add OpenStax at 0.16 GB, and Stack-Edu code content estimated at 0.3–0.8 GB of compressed transfer, for **about 9.1–9.6 GB**. That's above the 7.8 GB approved under D7, because parquet shards are 0.3–2.2 GB each and only whole files are downloaded. Files are spread across each dataset (not just the first ones) so the sample is representative.

### Pinned files

| Source | Dataset @ revision | File | Bytes | SHA-256 |
|---|---|---|---|---|
| fineweb_edu | `HuggingFaceFW/fineweb-edu` @ `87f09149ef4734204d70ed1d046ddc9ca3f2b8f9` | `sample/10BT/000_00000.parquet` | 2,152,819,114 | `b1ba7b2ce4cb5ea6ef42dca40263eabb85f37700d01693a68e9b30a31d78e871` |
| fineweb_edu | same | `sample/10BT/007_00000.parquet` | 2,150,686,637 | `4b7d1f697d4afff7f5f65cb7aa4d83acc6db716da4d46ea23399d0c50608c6e3` |
| cosmopedia_v2 | `HuggingFaceTB/smollm-corpus` @ `3ba9d605774198c5868892d7a8deda78031a781f` | `cosmopedia-v2/train-00000-of-00104.parquet` | 1,174,424,341 | `5a25721146377d6e7f288c244e991df93e672b8cc3e535fd4aac5da4cdb1491d` |
| cosmopedia_v2 | same | `cosmopedia-v2/train-00052-of-00104.parquet` | 1,177,574,681 | `58bd3845daee2a873b897a35fb204bf7913069ee57ce29e7b618811385a110a1` |
| finemath | `HuggingFaceTB/finemath` @ `e92b25a616738fe95dc186b64dfb19f9c8525594` | `finemath-4plus/train-00000-of-00064.parquet` | 286,267,316 | `5d0b26114b4cf309c82a4ba8f6f45857480b27812e23a46b61b45e8bbed61fe5` |
| finemath | same | `finemath-4plus/train-00021-of-00064.parquet` | 289,304,294 | `38a5262c389a1b04cdebe2eaf7654c2c0a03e894e2a0b35e26a450682cf3651b` |
| finemath | same | `finemath-4plus/train-00042-of-00064.parquet` | 285,668,052 | `209b4839e8324cd849e58355092d12884a32f049201aaa1fb5072d6ea8232afe` |
| wikipedia | `wikimedia/wikipedia` @ `b04c8d1ceb2f5cd4588862100d08de323dccfbaa` | `20231101.en/train-00000-of-00041.parquet` | 420,296,449 | `382e7f6f09e488b24793a7f7cfc659879d5a22da2cf2efec6491665f0c019677` |
| wikipedia | same | `20231101.en/train-00020-of-00041.parquet` | 225,141,733 | `79ee06627f4ba2fec056fcd23c077a29238bbcbacc3187e8d1a0b47e663e9c7a` |
| stack_edu_ids | `HuggingFaceTB/stack-edu` @ `eeec5caac5cc3758a18f1d3ba4416837a9ba814c` | `Python/train-00000-of-00005.parquet` | 500,150,393 | `f0e25975bff184163a7ff1aca53678617c6eace1328b1b2c51a39ff79a6262bd` |
| openstax | `crumb/openstax-text` @ `8f502ca45f9f05cb5673eae445b7a97a4e8c4349` | all 76 `data/*.txt` files, listed via the tree API at that revision | ~160 MB in total | record each file's LFS SHA-256 from the tree API and verify it |

### Stack-Edu code content

- **Filter:** keep only rows of the pinned ID file whose `license_type` is the permissive value. First list the distinct `license_type` values with counts in `REPORT.md`. If anything other than a permissive value and `no_license` appears, stop and report.
- **Order:** sort the kept rows by `sha256(blob_id)`, a deterministic shuffle.
- **Fetch:** `GET https://softwareheritage.s3.amazonaws.com/content/{blob_id}` without credentials. The bucket is owner-paid. Bodies are gzip-compressed; decode them as UTF-8 with `errors="replace"` and count the replacements.
- **Concurrency:** at most 16 requests at a time. A missing key (404) is counted as missing, never retried forever.
- **Target:** stop fetching when the decoded text of kept files reaches **870 MB**. That's 0.22B tokens × 3.44 bytes/token (measured by the C2 tokenizer on Python) × 1.15 headroom.
- **Timing gate:** fetch the first **2,000** files, then write the measured rate (files/s, MB/s), the miss rate, and the ETA for the rest to `REPORT.md`. Then **stop with status `AWAITING_GO: stack_edu_bulk`**. The bulk fetch runs only after Himank or Rook says go.
- **Terms:** use is subject to The Stack v2 terms of use, including honoring developer opt-outs. Record the Stack-Edu revision in the manifest, so a later refresh can pick up opt-out removals.

## Documents

Every document becomes one JSON line:

```json
{"id": "<source>:<native_id>", "source": "<source>", "text": "...", "meta": {"license": "...", "file": "...", "row": 0}}
```

- **Native ID:** the dataset's own ID column if it has one. Otherwise `<file_stem>:<row_index>`. Log the choice for each source in `DECISIONS.md`.
- **OpenStax:** split each book at blank-line paragraph boundaries into chunks of 8,000 characters or fewer. ID: `openstax:<book_file_stem>:<chunk_index>`.
  - **Per-book license:** match each book's file name to its title in OpenStax's catalog (`https://openstax.org/apps/cms/api/v2/pages/?type=books.Book&fields=title,license_name&limit=250`) and record that license. If a book doesn't match, record `unknown`. Under D9 it's kept either way, but list it.

## Pipeline steps (in order; every step writes counts in, counts out, and a reason for each drop)

1. **Freeze the validation split, before anything else.**
   - A document is in validation when `int(sha256(id).hexdigest()[:8], 16) % 100 == 0`, which is about 1%.
   - Write sorted IDs to `data/val_ids/<source>.txt` and their hashes to `data/val_ids/SHA256SUMS`.
   - If these files already exist and a rerun would produce different contents, **fail**. Never overwrite them.
2. **Clean:**
   - Apply Unicode NFC normalization and strip leading and trailing whitespace.
   - Drop documents shorter than 200 characters (100 for code) or longer than 200,000 characters.
   - **English check (prose only):** the share of whitespace-separated words found in a fixed list of 100 common English stopwords must be at least 0.05. Commit the list in the code.
   - If any source loses more than 5% of its documents at this step, stop and report. FineMath's LaTeX-heavy text is the risk.
3. **Remove duplicates:**
   - **Exact:** SHA-256 of the lowercased text with whitespace collapsed.
   - **Near-duplicates:**
     - MinHash over word 5-grams with 128 permutations (numpy) and LSH with 16 bands of 8 rows. A pair is a duplicate when the estimated Jaccard similarity is at least 0.8.
     - Run prose and code separately.
     - Validation documents are always kept. A training document that duplicates a validation document is dropped.
     - Among training duplicates, keep the document with the smallest `id`.
4. **Remove eval contamination**, from both train and validation:
   - Normalize each eval item's `prompt` and `reference`: lowercase, then split into tokens of letters and digits.
   - Drop any document that contains any 13-token sequence from those items.
   - For an item whose prompt has fewer than 13 tokens, drop documents containing the whole normalized prompt.
   - Report hits per source and per eval-item ID.
5. **Scrub personal data:**
   - Replace email addresses with `<|email|>`.
   - Replace phone numbers with `<|phone|>`. Only these formats count: `+CC` followed by groups separated by spaces or dashes, or `(NNN) NNN-NNNN`. Bare digit runs are never touched, because they're math.
   - Replace public IPv4 addresses with `<|ip|>`. Loopback, private, and `0.0.0.0` addresses are left alone.
   - Report counts per source, plus 20 random before-and-after samples.
6. **Write the output:**
   - Path: `data/clean/<source>/{train,val}/part-NNNNN.jsonl.gz`, at most 256 MB uncompressed per part.
   - Documents are sorted by `id`, and gzip uses `mtime=0`, so the same inputs give byte-identical output.
   - **C1 doesn't trim to the shares.** It keeps every document that survives. C4 samples exact token shares after the final tokenizer is trained.
7. **Write the manifest `data/MANIFEST.json`.** Per source, it records:
   - dataset, revision, files with bytes and SHA-256;
   - license and attribution text;
   - document and byte counts after each step;
   - train and validation counts and bytes;
   - Stack-Edu fetch and miss counts.

## Long-running behavior

- **Background runs:** each step runs in the background, logging to `data/logs/<step>.log` with units done out of the total, the rate, and the ETA.
- **Resumable:** every step can resume and is idempotent per file. A finished step leaves a marker file, so a relaunch skips completed work.
- **Peak memory:** keep it at or below 12 GB, and stream parquet by row group.

## Tests (`data/test_pipeline.py`, `unittest`, offline fixtures only, all within 75 s)

1. **Split:** the same IDs always land in the same split. Rerunning against an existing `val_ids` file with different content fails loudly.
2. **Duplicates and contamination**, on one fixture:
   - an exact duplicate is dropped;
   - a one-word-changed near-duplicate is dropped;
   - a training document that duplicates a validation document is dropped and the validation document kept;
   - a document containing a 13-token span from an eval item is dropped;
   - a short eval prompt is caught by whole-prompt matching;
   - a clean document survives.
   Check the exact expected counts.
3. **Personal data and determinism:**
   - email, phone, and public IP addresses are replaced;
   - `127.0.0.1`, `192.168.1.1`, a version string, and the digit runs in a math expression are untouched;
   - two full runs on the fixture produce byte-identical output files.

## Stop and report (never work around)

- TLS error
- size or SHA-256 mismatch after a retry
- going over the download cap
- an unexpected `license_type` value
- a source losing more than 5% at the cleaning step
- a validation-split mismatch
- any source ending below its minimum training text (UTF-8 bytes after step 5). The minimum is 0.5 × its token share × 3.44 bytes/token:

  | Source | Minimum training text |
  |---|---|
  | fineweb_edu | 1.70 GB |
  | cosmopedia_v2 | 0.76 GB |
  | finemath | 0.57 GB |
  | stack_edu (code) | 0.38 GB |
  | wikipedia | 0.26 GB |

  OpenStax has no minimum; just report its size. These are sanity floors, not targets.

## Report back

**`data/REPORT.md`:**
- a per-source, per-step counts table, computed by script;
- download verification results;
- Stack-Edu timing, miss rate, and ETA;
- 10 random training documents per source (first 300 characters) for Rook's spot check;
- personal-data samples;
- contamination hits;
- anything uncertain.

**`data/DECISIONS.md`:** each decision logged when it's made, with its time.

## Done means

- All pinned files are downloaded and verified within the cap.
- The Stack-Edu bulk fetch is complete after the go.
- Steps 1–7 are complete, with counts.
- The 3 tests pass, with real output pasted into `REPORT.md`.
- Nothing outside `data/` was changed.

Rook verifies independently before C4 starts. That includes recomputing a sample of the split assignments, contamination checks, and duplicate drops from source.
