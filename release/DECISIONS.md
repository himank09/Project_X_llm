# R1 decisions log

Newest last. Times from `date` (IST).

## D0. INCIDENT: bare `ssh-keygen` was run once (08:58 IST)

While checking whether `ssh-keygen` was installed, I ran `ssh-keygen 2>&1 | head -3` with no arguments.
With no arguments, `ssh-keygen` starts generating an ed25519 key pair interactively. Its default save path is
`~/.ssh/id_ed25519`. The log shows only `Generating public/private ed25519 key pair.`; the process then sat at the
"Enter file in which to save the key" prompt. I killed it by its task handle within about 30 seconds.

- OpenSSH's order is: generate the key in memory, ask for the filename, then create `~/.ssh` if needed, then write.
  The process was blocked at the filename prompt, so it most likely wrote nothing. **I have not verified this**,
  because the contract forbids me from listing or reading `~/.ssh`. Himank should check `ls -la ~/.ssh` for an
  `id_ed25519`/`id_ed25519.pub` (or a newly created `~/.ssh` directory) timestamped 2026-12-21 around 08:58 IST.
- Prevention from here on: existence checks use `command -v`; every `ssh-keygen` call (in code and in the shell) passes
  explicit `-f` paths under a temp dir or a user-supplied path, and runs with `stdin=DEVNULL` (or SHA256SUMS piped in for
  verify) so a prompt can never wait on input or fall back to a default path.

## D1. Magic bytes

`runtime/FORMAT.md` §1.1: `.xlm` bytes 0..3 are ASCII `XLM1`. `make_release` reads only the first 4 bytes. It does not
fully validate the header (the runtime does that, fail-closed); the contract asks only for the magic check.

## D2. Version regex

`^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$` with `re.ASCII`, matched with `fullmatch` (Python's `$` accepts a trailing
newline). No leading zeros, no `v` prefix, no pre-release or build suffix, as the contract says `MAJOR.MINOR.PATCH`.

## D3. Input checks use `lstat`, before anything is created

Missing, symlink, or not-regular is checked with `os.lstat` + `stat.S_ISLNK`/`S_ISREG`, so a symlink is refused even if
it points to a regular file. Every check (inputs, version, magic, basename collisions, `--out` exists, key file present)
runs before `--out` is created, so a refused run leaves nothing behind. `--out` existence uses `os.path.lexists`, so a
dangling symlink at `--out` also counts as existing.

## D4. The key file is not an "input"

The symlink/regular-file rule applies to the bundled inputs (`--model`, `--vocab`, `--card`, `--extra`). The `--key`
path is only passed through to `ssh-keygen`; I check that it and `<key>.pub` exist (so the error is clear and early) but
never open, read, stat-for-content, or copy either. The fingerprint comes from `ssh-keygen -l -f <key>.pub`.

## D5. Reserved and unsupported names

An input whose basename is `SHA256SUMS`, `SHA256SUMS.sig`, or `release.json` is refused: it would collide with the
bundle metadata. Same-basename inputs are refused as the contract says. A basename containing `..`, `\`, a newline, a
CR, or NUL is refused too, because `verify_release` would reject the resulting `SHA256SUMS` line (no escaping is used).

## D6. Bundle layout and failure cleanup

`<out>/xlm-<version>/` holds the copied inputs plus `SHA256SUMS`, `SHA256SUMS.sig`, and `release.json`. Copies use
`shutil.copyfile` and are re-hashed from the copy (not the source) so the sums describe what's actually bundled.
`--out` is created with `os.mkdir` (atomic, fails if it exists), so even if something appears at `--out` between the
existence check and creation, it is refused with the same message and not touched. If a later step fails (for example
`ssh-keygen` refuses the key), `make_release` removes the `--out` directory it created in this run (and only that one),
so a half-built bundle is never left that looks complete. Missing parents of `--out` are created and left in place.

## D7. `release.json` contents

`format: 1`, `version`, `build_time_utc` (ISO 8601 with `Z`), `namespace: "xlm-release"`, `public_key_fingerprint`
(the full `ssh-keygen -l` line: bits, `SHA256:` fingerprint, comment, type), and `files`: a list of
`{name, size, sha256}` sorted by name, for the bundled inputs only. **Revision 1 (D15) superseded the original rule
here:** `release.json` is now written before `SHA256SUMS` and listed in it, so the signature covers it. It is no
longer informational. Note: the `ssh-keygen -l` line includes the public key's comment (often `user@host`), so it
lands in `release.json`.

## D8. Verify: parse strictly, then check the signature, then hashes

Order: signature first (contract), then strict parse of `SHA256SUMS`, then directory listing, then hashes. A line must
match `^[0-9a-f]{64}  [^\n]+$` exactly, end with `\n`, and not be blank. Uppercase hex, the `*` binary marker, CRLF, and a
missing final newline are all "malformed". Names containing `/`, `\`, NUL, or equal to `.`/`..` or containing `..` are
"path traversal" (the contract says "contains `/` or `..`"; I also reject backslash and NUL). An empty `SHA256SUMS` is
refused. Listed files must be regular files and not symlinks (a symlink could point outside the bundle). Any directory
entry not listed and not one of `SHA256SUMS`, `SHA256SUMS.sig` is an "unlisted extra file", including subdirectories
and dotfiles (Revision 1 removed `release.json` from this list; it must be listed).

## D9. Verify: run every check, report every failure, exit 1 if any

After a signature failure, verify stops immediately (nothing in an unsigned list can be trusted). After a parse failure
it also stops. Otherwise it prints one line per listed file (`OK` / `FAIL`), plus one line per missing or extra file, and
exits 0 only if everything passed. Exit codes: 0 pass, 1 verification failure, 2 usage error (argparse).

## D10. `-Y verify` is called exactly as the contract writes it

`ssh-keygen -Y verify -f <allowed_signers> -I <identity> -n xlm-release -s <bundle>/SHA256SUMS.sig`, `SHA256SUMS` bytes
on stdin. The bytes passed on stdin are the same bytes then parsed and hashed (read once into memory), so there is no
window where a different `SHA256SUMS` is verified than the one checked.

## D11. Tests

Throwaway ed25519 keys made with `ssh-keygen -q -t ed25519 -N "" -C <comment> -f <tmpdir>/...` inside
`tempfile.TemporaryDirectory()`, deleted on exit. Scripts are run as subprocesses (`python -m release.make_release`)
with `cwd` = repo root, so exit codes and messages are tested end to end. The `.xlm` is built with
`runtime.export.make_random` on the 24-dim, 2-layer, vocab-64 tiny config from `runtime/test_runtime.py`; I use
`vocab_size` 272 with `make_synthetic_tokenizer(272)` so a real `.vocab` v2 exists and the runtime's `--vocab` hash path
is exercised, recorded in the `.xlm` header via `vocab_sha256`.

Every test subprocess (python and `ssh-keygen`) runs with `HOME` set to a directory inside the test's temp dir and
`SSH_AUTH_SOCK` removed. Defense in depth after D0: even a mistaken `ssh-keygen` call without `-f` could only touch the
temp dir, and the user's agent is never consulted.

Path-traversal, duplicate, and malformed cases are written into `SHA256SUMS` and then **re-signed with the test key**,
so they get past the signature check and exercise the parser. Without re-signing they would only test the signature.

## D12. A non-key `--key` makes `ssh-keygen` fall back to the agent

Observed in `test_bad_key`: when `--key` exists but isn't a parseable private key, `ssh-keygen -Y sign` treats it as
a public key and tries `ssh-agent` ("Couldn't load public key ..."). With a real `.pub` passed as `--key` and an agent
holding the matching key, signing would succeed via the agent. I left this as is: it's `ssh-keygen`'s documented
behavior and the signature is still made by the right key. `make_release` reports the failure with ssh-keygen's message
and removes `--out`. (Since Revision 1, `ssh-keygen -l` on the `.pub` runs before signing, so a bad `.pub` fails
there first; `test_bad_key` now covers both, see D19.)

## D13. Mutation check of the tests (09:03 IST)

I disabled one defense at a time and re-ran the suite (files restored after each; final run green):
7 of 8 mutations were caught (signature exit check, extra-file check, duplicate check, traversal check, hash compare,
input symlink check, magic check). The 8th, removing the `--out` existence check, was **not** caught, because the
atomic `os.mkdir` backstop (D6) refuses with the same message. That is redundancy, not a test gap.

## D14. Files written outside `release/`

The first test run's output went to `/tmp/r1_test_run1.log`, which went against "create files only inside `release/`". I
deleted it at 09:04 IST and kept every later run's output on stdout only. Tests create and delete their own
`tempfile.TemporaryDirectory()` as the contract allows. I also saw `MODEL_CARD.md`, `PROJECT_NOTES.md`, `CHANGELOG.md`,
`PROGRESS.*`, and `progress.json` at the repo root change during this session (08:59 to 09:03 IST). That was another
writer, not me: I made no edits outside `release/`.

# Revision 1 (2026-12-21, 09:12 to 09:18 IST)

Rook's finding: the signature didn't cover the version, so a signed `xlm-1.0.0` copied to `xlm-2.0.0` with an edited
`release.json` passed `verify_release`. Fix applied only inside `release/`.

## D15. `make_release`: `release.json` before `SHA256SUMS`, and listed in it

Order is now: copy inputs, `ssh-keygen -l` on the `.pub` (fingerprint), write `release.json`, write `SHA256SUMS` over
the inputs plus `release.json` (sorted by name), sign. `release.json` keeps the same fields (D7). Its `files` list holds
only the bundled inputs, so it contains no hash of itself and nothing derived from `SHA256SUMS`. `release.json` stays a
reserved input name (D5). The printed verify command now includes `--expect-version <version>`, and the no-repo command
says to check the version in `release.json` by hand.

## D16. `verify_release`: order of the new checks

1. Signature (unchanged), then strict parse (unchanged; `SHA256SUMS` and `SHA256SUMS.sig` may still not list themselves).
2. **`release.json` must be listed**, checked right after the parse and before any file is hashed. It stops immediately
   (`release.json is not listed in SHA256SUMS, so the version is not signed`), because without it nothing about the
   version is signed. Since `ALLOWED_UNLISTED` is now just `SHA256SUMS` and `SHA256SUMS.sig`, an unlisted `release.json`
   would also be caught as an unlisted extra file; the explicit check gives the clearer message.
3. Per-file hashes and the extra-file scan (unchanged), all reported.
4. Only if all of that passed: parse `release.json`, check `version`, check the directory name, check
   `--expect-version`. The first failure stops. Then `version: <v>` is printed on its own line, and the `PASSED` line
   also names the version.

## D17. `release.json` is hashed and parsed from the same bytes

For `release.json` only, verify reads the file into memory once, hashes those bytes, and later parses those same bytes.
A file swapped between hashing and parsing can't slip through. It reads at most 1 MiB + 1 byte, and a larger file fails
(`FAIL  release.json: larger than 1048576 bytes`) instead of being loaded whole. A real `release.json` is about 1 KB.
Not tested: it's a memory guard, not a security boundary, since a larger file can't match the signed hash anyway.

## D18. What counts as a valid `version`, and how the directory name is checked

- Bad JSON, including non-UTF-8 bytes: `release.json is not valid JSON (<parser message>)`.
- Not a JSON object, or no `version` key: `release.json has no "version"`.
- The contract only asks for "missing `version`". I also refuse a `version` that isn't a string matching the same
  `MAJOR.MINOR.PATCH` rule `make_release` enforces (D2): `release.json version <repr> is not MAJOR.MINOR.PATCH`. Without
  this, a non-string or a value like `../0.1.0` would only fail later with a confusing name-mismatch message. The regex
  is duplicated in `verify_release.py` rather than imported, so the verifier stays standalone.
- Directory name: checked twice, both must equal `xlm-<version>`: the name as given (`os.path.abspath`, which handles
  `.` and a trailing slash without following symlinks) and the real name (`Path.resolve()`). So a symlink named
  `xlm-2.0.0` that points at a real `xlm-0.1.0` fails, and so does a symlink named `xlm-0.1.0` that points at a
  directory with a different name. Message: `bundle directory[ (symlinks resolved)] name '<n>' does not match the signed
  version <v> (expected 'xlm-<v>')`.
- `--expect-version` is compared as an exact string, with no normalization: `v0.1.0` or `0.1` against `0.1.0` fails
  (`version mismatch: bundle is signed as <v>, --expect-version is '<x>'`). It is optional, as the contract says; the
  README calls it the recommended way to verify.

## D19. Existing tests: assertions that had to change, and why

No existing test was deleted or loosened. These assertions changed because the fix changes the bundle's content:

- `test_happy_path`: the expected `SHA256SUMS` now includes `release.json`. `PASSED` now reads `5 files match
  SHA256SUMS, version 0.1.0` (was `4 files`). It also asserts the `version: 0.1.0` line, the `release.json` OK line, and
  `--expect-version` in the printed verify command. `release.json`'s own `files` list is still the 4 inputs.
- `test_path_traversal`, `test_duplicate_entry`, `test_malformed_lines`: the appended bad line is now line 6, not 5,
  because `SHA256SUMS` has 5 lines. Line numbers are now computed from the base `SHA256SUMS` rather than hard-coded.
- `test_malformed_lines` "lists_metadata": listing `release.json` is now required, not malformed. The subtest now
  checks that listing `SHA256SUMS` or `SHA256SUMS.sig` is still refused.
- `test_tampered_byte_in_each_file` now also covers `release.json`.
- `test_bad_key`: the fingerprint step now runs before signing, so a fake key with a fake `.pub` fails at
  `ssh-keygen -l failed`. To keep the original `ssh-keygen -Y sign failed` assertion meaningful, a second case pairs a
  fake private key with a valid `.pub`.
- `test_no_extra_and_shasum_compatible`: the `shasum` subprocess didn't pass `env`, so it ran with the real `HOME`.
  It now uses the test env (temp `HOME`, no `SSH_AUTH_SOCK`) and `stdin=DEVNULL`, like every other test subprocess.

## D20. New tests

`test_relabel_attack` (Rook's exact attack, with and without `--expect-version 2.0.0`), `test_renamed_dir` (3 renamed
copies plus 2 symlink variants), `test_meta_dropped_from_sums_and_resigned` (re-signed with the real key; also with
`release.json` deleted), `test_expect_version` (match passes; 5 mismatches fail), and `test_bad_meta_validly_signed`
(6 content cases, each re-signed with the real key so they get past the signature and hashes). The happy path is still
`test_happy_path`. Each failing case also asserts that no `version:` line was printed.

Mutation check (09:14 IST): I disabled each new defense one at a time and ran the suite through a scratch script that
restores the file in a `finally`. All 6 were caught: release.json not listed by `make_release` (27 failures), the
listing requirement (1), the directory-name check (5), the `--expect-version` check (5), the version-format check (2),
and the missing-version check (2). Both source files were hash-identical to the pre-mutation versions afterwards.

## D21. Files touched outside `release/`

Only scratch work in my conversation's scratch directory (the mutation script, a case-output script, and the test log).
One slip: the mutation command saved the pre-mutation source hashes to `/tmp/r1rev1_before.sha`, which went against
"create files only inside `release/`". The same command deleted it after the hash check. No other files were created
outside `release/`. I didn't read, list, or create anything under `~/.ssh`, didn't open any key or credential file, and
didn't run git. Every subprocess the tests start runs with `HOME` set to a temp directory and `SSH_AUTH_SOCK` removed.
