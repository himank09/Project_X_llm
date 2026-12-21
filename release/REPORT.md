# R1 report: signed release bundle tooling

Date: 2026-12-21, 08:58 to 09:05 IST. Contract: `contracts/R1_release.md`. Decisions: [DECISIONS.md](DECISIONS.md).

> [!WARNING]
> **Incident (D0): read this first.** At 08:58 IST I ran bare `ssh-keygen` (no arguments) to check it was installed.
> With no arguments it starts generating an ed25519 key pair whose default save path is `~/.ssh/id_ed25519`. It printed
> `Generating public/private ed25519 key pair.` and stopped at the filename prompt. I killed it by its task handle
> within about 30 s. OpenSSH asks for the filename before it creates `~/.ssh` or writes anything, so most likely
> nothing was written. **I haven't verified that**, because I may not look in `~/.ssh`. Please run `ls -la ~/.ssh` and
> check for an `id_ed25519` / `id_ed25519.pub`, or a newly created `~/.ssh`, timestamped about 08:58 IST today. From
> then on, every `ssh-keygen` call has used explicit `-f` paths and `stdin=DEVNULL`, and the tests set `HOME` to a temp
> dir.

## What was built

| File | Purpose |
|---|---|
| `release/__init__.py` | Package marker |
| `release/make_release.py` | Builds `<out>/xlm-<version>/` with the inputs, `SHA256SUMS`, `SHA256SUMS.sig` (`ssh-keygen -Y sign -n xlm-release`), and `release.json`. Prints the verify command and the `.xlm` SHA-256 for `--sha256`. |
| `release/verify_release.py` | Runs `ssh-keygen -Y verify` (SHA256SUMS on stdin), strictly parses `SHA256SUMS`, re-hashes every file, flags missing and extra files. Prints one line per file. Exit 0 only if everything passes. |
| `release/test_release.py` | 28 unittest tests after Revision 1 (23 originally; dozens of subtests). Throwaway ed25519 keys in a `TemporaryDirectory`. |
| `release/README.md` | User-facing verify instructions |
| `release/DECISIONS.md` | D0 to D14; Revision 1 adds D15 to D21 |

Standard library plus `/usr/bin/ssh-keygen` only. No new dependencies, no network, no git. The `.xlm` magic (`XLM1`) comes
from `runtime/FORMAT.md` §1.1. The test model is built with `runtime/export.py` `make_random` (dim 24, 2 layers,
2 heads, ffn 36, vocab 272) plus a real `.vocab` v2 from `make_synthetic_tokenizer(272)`.

## Exact test output (09:05 IST)

```
$ .venv/bin/python -m unittest -v release/test_release.py
test_bad_key (release.test_release.ReleaseTests.test_bad_key) ... ok
test_bad_version (release.test_release.ReleaseTests.test_bad_version) ... ok
test_duplicate_basename_and_reserved_name (release.test_release.ReleaseTests.test_duplicate_basename_and_reserved_name) ... ok
test_duplicate_entry (release.test_release.ReleaseTests.test_duplicate_entry) ... ok
test_existing_out (release.test_release.ReleaseTests.test_existing_out) ... ok
test_extra_file (release.test_release.ReleaseTests.test_extra_file) ... ok
test_happy_path (release.test_release.ReleaseTests.test_happy_path) ... ok
test_listed_file_is_symlink (release.test_release.ReleaseTests.test_listed_file_is_symlink) ... ok
test_malformed_lines (release.test_release.ReleaseTests.test_malformed_lines) ... ok
test_missing_and_non_regular_input (release.test_release.ReleaseTests.test_missing_and_non_regular_input) ... ok
test_missing_file (release.test_release.ReleaseTests.test_missing_file) ... ok
test_missing_signature_or_sums (release.test_release.ReleaseTests.test_missing_signature_or_sums) ... ok
test_no_extra_and_shasum_compatible (release.test_release.ReleaseTests.test_no_extra_and_shasum_compatible) ... ok
test_non_xlm_model (release.test_release.ReleaseTests.test_non_xlm_model) ... ok
test_path_traversal (release.test_release.ReleaseTests.test_path_traversal) ... ok
test_runtime_sha256 (release.test_release.ReleaseTests.test_runtime_sha256) ... ok
test_symlinked_input (release.test_release.ReleaseTests.test_symlinked_input) ... ok
test_tampered_byte_in_each_file (release.test_release.ReleaseTests.test_tampered_byte_in_each_file) ... ok
test_tampered_sha256sums (release.test_release.ReleaseTests.test_tampered_sha256sums) ... ok
test_tampered_signature (release.test_release.ReleaseTests.test_tampered_signature) ... ok
test_wrong_identity (release.test_release.ReleaseTests.test_wrong_identity) ... ok
test_wrong_namespace (release.test_release.ReleaseTests.test_wrong_namespace) ... ok
test_wrong_signer_key (release.test_release.ReleaseTests.test_wrong_signer_key) ... ok

----------------------------------------------------------------------
Ran 23 tests in 2.841s

OK
exit=0
```

The runtime check **ran; it was not skipped**: `runtime/xlm` exists. With the printed hash it exited 0. With a
one-character-wrong hash it exited non-zero with `SHA-256 mismatch`.

Happy path also checks: the exact `SHA256SUMS` bytes, recomputed independently in the test; byte-identical copies;
`release.json` sizes, hashes, and fingerprint against `ssh-keygen -l`; no `PRIVATE KEY` and no public-key blob anywhere
in the bundle or the output; the printed `.xlm` hash; and that stock `shasum -a 256 -c SHA256SUMS` accepts the file.

**Mutation check (D13):** disabling each of 8 defenses one at a time made the suite fail for 7. The 8th (the `--out`
existence pre-check) is backstopped by an atomic `os.mkdir` that refuses with the same message.

## Every fail-closed case and its message (exit 1 in all cases, observed)

The `SHA256SUMS` line numbers below are the post-Revision 1 values (5 listed files). The Revision 1 cases are listed
in their own table at the end of this report.

### verify_release.py

Signature failures stop before any file is trusted. Parse failures stop too. File-level failures are all reported, then
the script exits 1.

| Case | Message |
|---|---|
| Tampered byte in `tiny.xlm` / `tiny.vocab` / `MODEL_CARD.md` / `LICENSE.txt` (each separately) | `FAIL  <name>: hash mismatch (expected <hex>, got <hex>)`, exactly one FAIL line |
| Tampered `SHA256SUMS` | `FAIL  bad signature on SHA256SUMS (ssh-keygen exit 255: Could not verify signature. \| Signature verification failed: incorrect signature)` |
| Tampered `SHA256SUMS.sig` | `FAIL  bad signature on SHA256SUMS (... Signature verification failed: key type does not match)` |
| Wrong signer key (allowed_signers lists another key; also a bundle re-signed by an attacker key) | `FAIL  bad signature on SHA256SUMS (ssh-keygen exit 255: Could not verify signature.)` |
| Wrong identity | `FAIL  bad signature on SHA256SUMS (ssh-keygen exit 255: Could not verify signature.)` |
| Wrong namespace (re-signed with `-n file`) | `FAIL  bad signature on SHA256SUMS (... Couldn't verify signature: namespace does not match)` |
| Extra file (`evil.bin`, `.hidden`, a subdirectory) | `FAIL  <name>: unlisted extra file` |
| Missing listed file | `FAIL  tiny.vocab: listed file missing` |
| Listed file replaced by a symlink | `FAIL  MODEL_CARD.md: listed file is not a regular file` |
| Missing `SHA256SUMS.sig` / `SHA256SUMS` | `FAIL  <name> missing or not a regular file in <bundle>` |
| Path traversal (`../escape.bin`, `sub/file.bin`, `..`, `a..b`, `back\slash`), validly signed | `FAIL  path traversal in SHA256SUMS line 6: '<name>'` |
| Duplicate entry, validly signed | `FAIL  duplicate entry in SHA256SUMS line 6: 'LICENSE.txt'` |
| Malformed line, validly signed: uppercase hex, one space, `*` binary marker, 63-char hash, CRLF, blank line, empty name | `FAIL  malformed SHA256SUMS line 6: b'...'` |
| No final newline | `FAIL  malformed SHA256SUMS line 5: missing final newline` |
| Empty `SHA256SUMS` | `FAIL  malformed SHA256SUMS: file is empty` |
| `SHA256SUMS` lists `SHA256SUMS` or `SHA256SUMS.sig` (originally `release.json`; since Revision 1, `release.json` must be listed) | `FAIL  malformed SHA256SUMS line 6: lists bundle metadata file '<name>'` |

Also implemented but not exercised by a test: `bundle directory not found`, `--allowed-signers file not found`,
`ssh-keygen not found on PATH`, `ssh-keygen -Y verify timed out`, and a non-UTF-8 name.

### make_release.py

Every refusal happens before `--out` is created. Each test asserts that `--out` doesn't exist afterwards.

| Case | Message |
|---|---|
| Existing `--out` (directory; also a dangling symlink) | `error: --out already exists (refusing to overwrite): <out>`, existing dir left untouched |
| Symlinked input (each of `--model`, `--vocab`, `--card`, `--extra`) | `error: --<flag> input is a symlink (refusing): <path>` |
| Missing input | `error: --vocab input is missing: <path>` |
| Not a regular file (directory) | `error: --card input is not a regular file: <path>` |
| Non-`.xlm` model (markdown file, empty file, `XLM2` magic) | `error: --model is not an .xlm file (first bytes b'...', expected magic b'XLM1'): <path>` |
| Bad version (`1.0`, `v1.0.0`, `01.0.0`, `1.0.0-rc1`, `1.0.0\n`, `1.0.0.0`, `1.a.0`, empty, Arabic-Indic digit) | `error: --version must be MAJOR.MINOR.PATCH (e.g. 1.0.0), got '<v>'` |
| Two inputs with the same basename | `error: two inputs share the basename 'MODEL_CARD.md' (--card: ... and --extra: ...)` |
| Input named `SHA256SUMS` / `SHA256SUMS.sig` / `release.json` | `error: --extra input name '<name>' is reserved for bundle metadata` |
| Missing key | `error: --key not found: <path>` |
| Key path that isn't a key | `error: ssh-keygen -Y sign failed (exit 255): Couldn't load public key <path>: ...`, partial `--out` removed |

Also implemented but not exercised by a test: an unsupported basename (`..`, `\`, newline, NUL), a missing `<key>.pub`,
an `ssh-keygen -l` failure, and `ssh-keygen` not found.

## What's left for the real release

1. **Himank creates and holds the real signing key**, outside this repo and outside any agent's reach. For example:
   `ssh-keygen -t ed25519 -C "<release identity>" -f <path you choose>`, with a passphrase. `make_release` passes the
   path straight to `ssh-keygen`, which asks for the passphrase on the terminal. Choose the `-C` comment deliberately:
   it appears in `release.json` through the `ssh-keygen -l` line (D7).
2. **Rook publishes the public key separately** as an `allowed_signers` line,
   `<release identity> namespaces="xlm-release" ssh-ed25519 AAAA...`, somewhere other than the release download (for
   example the repo README or a website), and fills the real identity into `release/README.md`.
3. When the trained model and `MODEL_CARD.md` (S1-H second half) exist, run
   `python -m release.make_release --model ... --vocab ... --card MODEL_CARD.md --version 1.0.0 --out dist --key <path>`,
   then run `verify_release` on the result against the published `allowed_signers` before uploading.
4. Not done here, by contract or rule: no CI wiring, no edits to `PROJECT_NOTES.md`, `CHANGELOG.md`, `FILE_INDEX.md`, or
   `SECURITY.md` (all outside `release/`), no git, and no two-track review. Rook reviews per the contract.

## Notes

- One file was created outside `release/`: the first test log, `/tmp/r1_test_run1.log`. I deleted it at 09:04 IST (D14).
- During the session `MODEL_CARD.md`, `PROJECT_NOTES.md`, `CHANGELOG.md`, `PROGRESS.*`, and `progress.json` at the
  repo root changed. That was another writer, not me.
- Superseded by Revision 1: the original version of this report noted that `verify_release` didn't check
  `release.json`. Rook's review showed this let an old release be relabeled as a newer one. `release.json` is now
  signed and verified; see below.

## Revision 1 (2026-12-21, 09:12 to 09:18 IST): the signature now covers the version

**Finding (Rook):** `release.json` wasn't listed in `SHA256SUMS`, and nothing signed named the version. A signed
`xlm-1.0.0` copied to `xlm-2.0.0`, with `release.json` edited to say 2.0.0, passed `verify_release` with exit 0.

**Fix (only files in `release/` changed; decisions D15 to D21):**

- `make_release` writes `release.json` **before** `SHA256SUMS` and lists it there, so the signature covers it.
  `release.json` contains no hash of itself and nothing derived from `SHA256SUMS`; its `files` list covers only the
  bundled inputs. `release.json` is **not informational any more**: it is signed content.
- `verify_release`:
  - fails closed if `release.json` isn't listed in `SHA256SUMS`;
  - after all hashes pass, parses `release.json` (the same bytes it hashed) and fails closed on bad JSON, a missing
    `version`, or a `version` that isn't `MAJOR.MINOR.PATCH`;
  - requires the bundle directory to be named exactly `xlm-<version>`, both as given and with symlinks resolved;
  - accepts an optional `--expect-version <v>` and fails closed on a mismatch;
  - prints `version: <v>` as a verified fact, only when everything passed;
  - `ALLOWED_UNLISTED` is now only `SHA256SUMS` and `SHA256SUMS.sig`.
- `README.md` documents `--expect-version` as the recommended way to verify, describes `release.json` as signed, and
  tells users of the no-repo route to check the version in `release.json` by hand.
- `make_release` computes the key fingerprint before signing, because `release.json` (which holds the fingerprint)
  must now exist before `SHA256SUMS` is signed. Its printed verify command includes `--expect-version`.

> [!NOTE]
> On macOS, `ssh-keygen -Y sign` may start an `ssh-agent` and create `~/.ssh/agent/`. Rook observed this in a run
> without an isolated `HOME`. The tests set `HOME` to a temp directory, so in tests this can only happen inside that
> temp directory. A real `make_release` run uses the real `HOME`. I didn't look in `~/.ssh` (or in the temp
> `HOME/.ssh`) to confirm it myself.

### Revision 1 fail-closed cases (observed output, exit 1 in every case)

| Case | Message |
|---|---|
| Relabel attack: `xlm-0.1.0` copied to `xlm-2.0.0` and `release.json` edited to 2.0.0 (with and without `--expect-version 2.0.0`) | `FAIL  release.json: hash mismatch (expected e436…b82b, got 5352…1233)` then `FAILED: 1 problem(s); do not use this bundle` |
| Directory renamed, nothing edited (`xlm-2.0.0`, `xlm-0.1.0-final`, `0.1.0`) | `FAIL  bundle directory name 'xlm-2.0.0' does not match the signed version 0.1.0 (expected 'xlm-0.1.0')` |
| Symlink named `xlm-2.0.0` pointing to the real `xlm-0.1.0` | `FAIL  bundle directory name 'xlm-2.0.0' does not match …` |
| Symlink named `xlm-0.1.0` pointing to a directory named `renamed` | `FAIL  bundle directory (symlinks resolved) name 'renamed' does not match …` |
| `release.json` dropped from `SHA256SUMS` and re-signed with the real key (also with `release.json` deleted) | `FAIL  release.json is not listed in SHA256SUMS, so the version is not signed` |
| `--expect-version` mismatch (`2.0.0`, `0.1.1`, `v0.1.0`, `0.1`, empty) | `FAIL  version mismatch: bundle is signed as 0.1.0, --expect-version is '2.0.0'` |
| `release.json` not JSON, or not UTF-8 (validly re-signed) | `FAIL  release.json is not valid JSON (Expecting property name enclosed in double quotes: line 1 column 2 (char 1))` |
| `release.json` is an array, or has no `version` (validly re-signed) | `FAIL  release.json has no "version"` |
| `version` is `1` or `'../0.1.0'` (validly re-signed) | `FAIL  release.json version '../0.1.0' is not MAJOR.MINOR.PATCH` |
| `SHA256SUMS` lists `SHA256SUMS` or `SHA256SUMS.sig` | `FAIL  malformed SHA256SUMS line 6: lists bundle metadata file '<name>'` |
| (make) fake key with a fake `.pub` | `error: ssh-keygen -l failed on <pub> (exit 255): <pub> is not a public key file.` |

Implemented but not tested: `release.json` larger than 1 MiB (`FAIL  release.json: larger than 1048576 bytes`, a memory
guard, D17), and the unreachable "internal error: release.json bytes were not captured".

Happy path, observed with `--expect-version 0.1.0` (exit 0):

```
OK    signature: Good "xlm-release" signature for release-test@xlm.invalid with ED25519 key SHA256:FERNwrbJXbvJM5QpUvLpEs69uSrIsggnfF1luxtlA9A
OK    LICENSE.txt: e20ec0d8879cb8072ab165a2fd1a8c4ed6ed0eb83c7401d9844afd870f9abff5
OK    MODEL_CARD.md: 1863a77a7157ebfb3e2d5a8378f81fb41ea674d8d609cad5f95e285147b5671a
OK    release.json: e436150a05479e7ca86062498d7bcac5ef018697b1a0015e5eb44c32dab3b82b
OK    tiny.vocab: 3ed76554bd8d1b2e5cc9b90f4ea94affc707603b211cc616a9c75ccbe5efd357
OK    tiny.xlm: 829eabadf9c216cb31f88bddcb5199815d544eec5e5bae8a66679ed040de8a92
version: 0.1.0
PASSED: signature valid, 5 files match SHA256SUMS, version 0.1.0
```

### Changes to existing tests

No existing test was deleted or loosened. Some assertions had to change because the bundle now has one more signed
file (details in D19): the expected `SHA256SUMS` and the `PASSED` count in `test_happy_path` (4 to 5 files, plus the
version); the bad-line numbers in the traversal, duplicate, and malformed tests (5 to 6, now computed from the base
file rather than hard-coded); the "lists metadata" subtest (now `SHA256SUMS`/`SHA256SUMS.sig`, since `release.json`
must be listed); `release.json` added to the tamper-each-file test; and `test_bad_key`, which now covers both the
`ssh-keygen -l` failure and the `-Y sign` failure. One fix to the original tests: the `shasum` subprocess in
`test_no_extra_and_shasum_compatible` ran with the real `HOME`. It now uses the temp-`HOME` env like every other test
subprocess.

### Mutation check (09:14 IST)

I disabled each new defense one at a time and re-ran the suite (each file restored in a `finally`; both hash-identical
afterwards). All 6 were caught: `make_release` not listing `release.json` (27 failures), the listing requirement (1), the
directory-name check (5), the `--expect-version` check (5), the version-format check (2), and the missing-version check
(2).

### Exact test output (09:16 IST)

```
$ .venv/bin/python -m unittest -v release/test_release.py
test_bad_key (release.test_release.ReleaseTests.test_bad_key) ... ok
test_bad_meta_validly_signed (release.test_release.ReleaseTests.test_bad_meta_validly_signed) ... ok
test_bad_version (release.test_release.ReleaseTests.test_bad_version) ... ok
test_duplicate_basename_and_reserved_name (release.test_release.ReleaseTests.test_duplicate_basename_and_reserved_name) ... ok
test_duplicate_entry (release.test_release.ReleaseTests.test_duplicate_entry) ... ok
test_existing_out (release.test_release.ReleaseTests.test_existing_out) ... ok
test_expect_version (release.test_release.ReleaseTests.test_expect_version) ... ok
test_extra_file (release.test_release.ReleaseTests.test_extra_file) ... ok
test_happy_path (release.test_release.ReleaseTests.test_happy_path) ... ok
test_listed_file_is_symlink (release.test_release.ReleaseTests.test_listed_file_is_symlink) ... ok
test_malformed_lines (release.test_release.ReleaseTests.test_malformed_lines) ... ok
test_meta_dropped_from_sums_and_resigned (release.test_release.ReleaseTests.test_meta_dropped_from_sums_and_resigned) ... ok
test_missing_and_non_regular_input (release.test_release.ReleaseTests.test_missing_and_non_regular_input) ... ok
test_missing_file (release.test_release.ReleaseTests.test_missing_file) ... ok
test_missing_signature_or_sums (release.test_release.ReleaseTests.test_missing_signature_or_sums) ... ok
test_no_extra_and_shasum_compatible (release.test_release.ReleaseTests.test_no_extra_and_shasum_compatible) ... ok
test_non_xlm_model (release.test_release.ReleaseTests.test_non_xlm_model) ... ok
test_path_traversal (release.test_release.ReleaseTests.test_path_traversal) ... ok
test_relabel_attack (release.test_release.ReleaseTests.test_relabel_attack) ... ok
test_renamed_dir (release.test_release.ReleaseTests.test_renamed_dir) ... ok
test_runtime_sha256 (release.test_release.ReleaseTests.test_runtime_sha256) ... ok
test_symlinked_input (release.test_release.ReleaseTests.test_symlinked_input) ... ok
test_tampered_byte_in_each_file (release.test_release.ReleaseTests.test_tampered_byte_in_each_file) ... ok
test_tampered_sha256sums (release.test_release.ReleaseTests.test_tampered_sha256sums) ... ok
test_tampered_signature (release.test_release.ReleaseTests.test_tampered_signature) ... ok
test_wrong_identity (release.test_release.ReleaseTests.test_wrong_identity) ... ok
test_wrong_namespace (release.test_release.ReleaseTests.test_wrong_namespace) ... ok
test_wrong_signer_key (release.test_release.ReleaseTests.test_wrong_signer_key) ... ok

----------------------------------------------------------------------
Ran 28 tests in 4.302s

OK
exit=0
```

The runtime check (`test_runtime_sha256`) **ran; it was not skipped**: `runtime/xlm` exists.

### Rules kept, and one slip

I didn't read, list, or create anything in `~/.ssh`, didn't open any key or credential file, and didn't run git. Every
subprocess the tests start runs with a temp `HOME` and no `SSH_AUTH_SOCK`. The only edits are in `release/`. One slip:
the mutation-check command briefly wrote `/tmp/r1rev1_before.sha` (pre-mutation source hashes) and deleted it in the
same command (D21). Bundles made by the original R1 code don't list `release.json`, so they now fail verification by
design. No real release exists yet, so nothing is affected.
