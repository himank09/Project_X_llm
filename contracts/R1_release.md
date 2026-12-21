# Contract R1: signed release bundle tooling (S1-H, first half)

Owner: Antigravity agent. Reviewer: Rook. Status: started 2026-12-21.

## Why
SECURITY.md S1-H requires a release bundle with `SHA256SUMS`, signed with `ssh-keygen -Y sign` (already on macOS,
nothing to install), and a separately published public key so users can check the files weren't altered.
The trained model doesn't exist yet. This builds and tests the tooling now, so the release is one command later.

## Files you own (create only these)
- `release/__init__.py`, `release/make_release.py`, `release/verify_release.py`, `release/test_release.py`,
  `release/README.md`, `release/REPORT.md`, `release/DECISIONS.md`.

## Off limits
Everything outside `release/`. No git commands. **Never read, list, copy, or create anything in `~/.ssh`**, and never
read `.env*` or any credential or key file. Tests create throwaway keys only, under a `tempfile.TemporaryDirectory()`,
and delete them. No network access. No new dependencies: standard library plus `ssh-keygen` only.

## make_release.py
`python -m release.make_release --model <file.xlm> --vocab <file.vocab> --card <MODEL_CARD.md> --version <semver>
--out <dir> --key <private key path> [--extra <file> ...]`
1. Refuse (exit non-zero, clear message) if:
   - `--out` already exists;
   - any input is missing, a symlink, or not a regular file;
   - `--version` isn't `MAJOR.MINOR.PATCH`;
   - the `.xlm` doesn't start with the runtime's magic bytes (read the format from `runtime/FORMAT.md`; don't edit it).
2. Copy the inputs into `<out>/xlm-<version>/`, keeping their basenames. Two inputs with the same basename are an error.
3. Write `SHA256SUMS` in the `sha256sum` format (`<64 hex>  <name>\n`, two spaces), sorted by name, covering every bundled
   file except `SHA256SUMS` and its signature.
4. Sign `SHA256SUMS` with `ssh-keygen -Y sign -f <key> -n xlm-release SHA256SUMS`, producing `SHA256SUMS.sig`.
   Use namespace `xlm-release` everywhere. Pass the key path through; never print or copy the key.
5. Write `release.json`: version, UTC build time, file sizes and hashes, the signing namespace, and the public key's
   fingerprint from `ssh-keygen -l -f <key>.pub`. Never the key itself.
6. Print the command a user runs to verify, and the `.xlm` SHA-256 to pass to the runtime's `--sha256`.

## verify_release.py
`python -m release.verify_release <bundle dir> --allowed-signers <file> --identity <id>`
- Verify `SHA256SUMS.sig` with `ssh-keygen -Y verify -f <allowed_signers> -I <identity> -n xlm-release -s SHA256SUMS.sig`
  (with `SHA256SUMS` on stdin).
- Then recompute every listed hash.
- Fail closed on all of these: a bad signature, a hash mismatch, a listed file missing, an **unlisted extra file** in the
  bundle dir (other than SHA256SUMS, .sig, release.json), a path in SHA256SUMS that contains `/` or `..`, a malformed
  line, or a duplicate entry.
- Exit 0 only when everything passes, and print one line per file.

## Tests (test_release.py, unittest, under 30 s, all keys throwaway in temp dirs)
1. **Happy path:** make a bundle with a tiny `.xlm` built by `runtime/export.py` (`make_random` with a tiny config;
   read how `runtime/test_runtime.py` builds small models). Verify passes.
2. **Every fail-closed case** in both scripts, each asserting a non-zero exit and its specific message. Cover:
   - a tampered byte in each bundled file;
   - a tampered SHA256SUMS;
   - the wrong signer key;
   - the wrong identity;
   - the wrong namespace;
   - an extra file;
   - a missing file;
   - path traversal;
   - a duplicate entry;
   - an existing `--out`;
   - a symlinked input;
   - a non-`.xlm` model;
   - a bad version.
3. **Runtime check:** if `runtime/xlm` exists, run it on the bundled model with `--sha256 <printed hash> --ids 1
   --steps 1` and expect exit 0, then with a wrong hash and expect non-zero. Skip with a stated reason if the binary is
   absent.

## Report
`release/REPORT.md`: what was built, the exact test output, every fail-closed case and its message, and what's left
for the real release (Himank creates and holds the real key; Rook publishes the public key separately).
`release/README.md`: short user-facing verify instructions. Log every decision in `release/DECISIONS.md`.
Stop when the report is written.

## Revision 1 (Rook's review, 2026-12-21)

**Finding:** the signature doesn't cover the version.
- `release.json` is not listed in `SHA256SUMS`, and nothing signed names the version.
- Rook copied a signed `xlm-1.0.0` bundle to `xlm-2.0.0`, edited `release.json` to say 2.0.0, and
  `verify_release` passed (exit 0). An old release can be passed off as a newer one.

Fix, editing only files in `release/`:
1. `make_release` writes `release.json` **before** `SHA256SUMS` and lists it in `SHA256SUMS`, so the signature covers it.
   `release.json` must not contain its own hash or anything derived from `SHA256SUMS`.
2. `verify_release`:
   - requires `release.json` to be listed in `SHA256SUMS` (fail closed otherwise);
   - after the hashes pass, parses it as JSON (fail closed on bad JSON or a missing `version`);
   - requires the bundle directory's name to be exactly `xlm-<version>`;
   - prints `version: <v>` as a verified fact.
   - `ALLOWED_UNLISTED` shrinks to `SHA256SUMS` and `SHA256SUMS.sig`.
3. Add an optional `--expect-version <v>` that fails closed on a mismatch, and document it in `README.md` as the
   recommended way to verify.
4. Tests for:
   - the relabel attack (copied dir plus edited `release.json`) failing;
   - a dir renamed without editing failing;
   - `release.json` dropped from `SHA256SUMS` and re-signed with the same key failing;
   - an `--expect-version` mismatch failing;
   - the happy path still passing.
5. `README.md` and `REPORT.md`:
   - stop calling `release.json` informational;
   - add a note that on macOS, `ssh-keygen -Y sign` may start an `ssh-agent` and create `~/.ssh/agent/`, as Rook
     observed in a run without an isolated HOME.

Keep every existing test passing. Update `REPORT.md` with a "Revision 1" section and exact test output, and log the
decisions in `DECISIONS.md`. Same rules as before: never touch `~/.ssh` or any key or credential file, and no git.
