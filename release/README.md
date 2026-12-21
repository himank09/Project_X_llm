# Verifying a Vyom release

Each release is a folder `vyom-<version>/` containing the model files, a `release.json` that states the version, a
`SHA256SUMS` list covering all of them (including `release.json`), and its signature `SHA256SUMS.sig`. Because
`release.json` is listed in the signed `SHA256SUMS`, the signature covers the version: an old release can't be
relabeled as a newer one. The signing public key is published separately from the release, as an `allowed_signers`
line:

```
<signer identity> namespaces="vyom-release" ssh-ed25519 AAAA...
```

Get that line from the separately published location, not from the same place you downloaded the release. Save it as
`allowed_signers`. You need `ssh-keygen`, which comes with macOS and most Linux systems.

## With this repo (recommended, strictest)

Pass the version you mean to install with `--expect-version`. This is the recommended way to verify:

```sh
python -m release.verify_release vyom-<version> --allowed-signers allowed_signers --identity "<signer identity>" \
    --expect-version <version>
```

Exit code 0 and `PASSED` mean the signature is valid, every listed file (including `release.json`) matches its hash,
nothing unlisted is in the folder, the signed version equals the folder name `vyom-<version>`, and it equals
`--expect-version`. The verified version is printed as `version: <v>`. Anything else prints `FAIL` lines and exits 1:
don't use the files. Without `--expect-version` the folder name is still checked against the signed version, but
nothing checks that it's the version you wanted.

## Without this repo

```sh
cd vyom-<version>
ssh-keygen -Y verify -f ../allowed_signers -I "<signer identity>" -n vyom-release -s SHA256SUMS.sig < SHA256SUMS
shasum -a 256 -c SHA256SUMS        # Linux: sha256sum -c SHA256SUMS
```

Both commands must succeed. Then open `release.json` and check that its `"version"` is the version you expect and
matches the folder name; on this route, nothing checks that for you. This route also doesn't flag extra files that
aren't listed in `SHA256SUMS`, so ignore any such files.

## Running the model

The bundle holds the model and its vocabulary, not the program that runs them. Build the runtime from this repository
first; it has no dependencies beyond a C compiler:

```sh
make -C runtime xlm             # macOS and Linux
runtime\build_windows.bat       # Windows (clang-cl)
```

Then run it, passing the model's SHA-256 so the runtime refuses a file that changed after you verified it. Take the
file names and the hash from the bundle's `release.json` (`files[]`), or from `SHA256SUMS`; the verifier has checked
that both agree with the files. The vocabulary is `tokenizer.vocab`:

```sh
runtime/xlm vyom-<version>/<model>.xlm --sha256 <64-hex hash> --vocab vyom-<version>/tokenizer.vocab \
    --chat "What is Newton's second law?" --steps 512 --stop-eos --calc
```

Keep all three of `--chat`, `--stop-eos`, and `--calc`:
- `--chat` wraps your question in the format the model was fine-tuned on. Without it, the model just continues your
  text.
- `--stop-eos` ends the answer when the model says it's done. Without it, generation runs for exactly `--steps` tokens.
- `--calc` turns on the calculator the model uses for arithmetic. Without it, numeric answers are much less reliable
  (see the model card).

## Building a release (maintainers)

```sh
python -m release.make_release --model m.xlm --vocab m.vocab --card MODEL_CARD.md --version 1.0.0 \
    --out dist --key <private key path> [--extra LICENSE ...]
```

Tests (about 4 seconds, throwaway keys only, temp `HOME`): `.venv/bin/python -m unittest -v release/test_release.py`

Note for macOS: `ssh-keygen -Y sign` may start an `ssh-agent` and create `~/.ssh/agent/` in the home directory of
whoever runs it. Rook observed this in a run without an isolated `HOME`. The tests point `HOME` at a temp directory so
this can't happen to your real home; a real `make_release` run uses your real `HOME`.
