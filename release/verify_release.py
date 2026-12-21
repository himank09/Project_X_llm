"""Verify a signed release bundle (Contract R1, Revision 1).

    python -m release.verify_release <bundle dir> --allowed-signers <file> --identity <id> [--expect-version <v>]

Fails closed (exit 1) on: a bad signature, a malformed or empty SHA256SUMS, a path in SHA256SUMS containing `/` or
`..`, a duplicate entry, `release.json` not listed in SHA256SUMS, a listed file that is missing or not a regular file, a
hash mismatch, an unlisted extra file in the bundle directory, a `release.json` that isn't JSON or has no valid
`version`, a bundle directory not named exactly `vyom-<version>`, or a version other than `--expect-version`.
Exit 0 only when every check passes; the signed version is then printed as `version: <v>`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

NAMESPACE = "vyom-release"
SUMS_NAME = "SHA256SUMS"
SIG_NAME = "SHA256SUMS.sig"
META_NAME = "release.json"
ALLOWED_UNLISTED = frozenset({SUMS_NAME, SIG_NAME})
LINE_RE = re.compile(rb"([0-9a-f]{64})  ([^\n\r]+)\n")
# Same rule as make_release.VERSION_RE; duplicated so this script has no imports from the build side.
VERSION_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", re.ASCII)
META_MAX_BYTES = 1 << 20  # release.json is read into memory to hash and parse the same bytes


class VerifyError(Exception):
    """A fail-closed stop: nothing after this point can be trusted."""


def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_signature(bundle: Path, sums: bytes, allowed_signers: str, identity: str) -> str:
    cmd = [
        "ssh-keygen", "-Y", "verify",
        "-f", allowed_signers,
        "-I", identity,
        "-n", NAMESPACE,
        "-s", str(bundle / SIG_NAME),
    ]
    try:
        res = subprocess.run(cmd, input=sums, capture_output=True, timeout=60, check=False)
    except FileNotFoundError:
        raise VerifyError("ssh-keygen not found on PATH") from None
    except subprocess.TimeoutExpired:
        raise VerifyError("ssh-keygen -Y verify timed out") from None
    detail = (res.stdout + res.stderr).decode("utf-8", "replace").strip()
    if res.returncode != 0:
        raise VerifyError(f"bad signature on {SUMS_NAME} (ssh-keygen exit {res.returncode}: {detail})")
    return detail


def parse_sums(sums: bytes) -> list[tuple[str, str]]:
    """Strict sha256sum-format parse. Returns [(name, hex)] in file order."""
    if not sums:
        raise VerifyError(f"malformed {SUMS_NAME}: file is empty")
    entries: list[tuple[str, str]] = []
    seen: set[str] = set()
    lines = sums.split(b"\n")
    if lines[-1] != b"":
        raise VerifyError(f"malformed {SUMS_NAME} line {len(lines)}: missing final newline")
    for lineno, raw in enumerate(lines[:-1], start=1):
        m = LINE_RE.fullmatch(raw + b"\n")
        if not m:
            raise VerifyError(f"malformed {SUMS_NAME} line {lineno}: {raw[:120]!r}")
        try:
            name = m.group(2).decode("utf-8")
        except UnicodeDecodeError:
            raise VerifyError(f"malformed {SUMS_NAME} line {lineno}: name is not UTF-8") from None
        if "/" in name or "\\" in name or "\0" in name or ".." in name or name == ".":
            raise VerifyError(f"path traversal in {SUMS_NAME} line {lineno}: {name!r}")
        if name in seen:
            raise VerifyError(f"duplicate entry in {SUMS_NAME} line {lineno}: {name!r}")
        if name in ALLOWED_UNLISTED:
            raise VerifyError(f"malformed {SUMS_NAME} line {lineno}: lists bundle metadata file {name!r}")
        seen.add(name)
        entries.append((name, m.group(1).decode("ascii")))
    return entries


def check_meta(meta_bytes: bytes, bundle: Path, expect_version: str | None,
               entries: list[tuple[str, str]]) -> str:
    """Parse the hash-verified release.json bytes, bind its version to the directory name, and check that its
    files[] matches the SHA256SUMS entries and the files on disk. Returns the version."""
    try:
        meta = json.loads(meta_bytes.decode("utf-8"))
    except ValueError as e:  # JSONDecodeError and UnicodeDecodeError are both ValueError
        raise VerifyError(f"{META_NAME} is not valid JSON ({e})") from None
    if not isinstance(meta, dict) or "version" not in meta:
        raise VerifyError(f'{META_NAME} has no "version"')
    version = meta["version"]
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise VerifyError(f"{META_NAME} version {version!r} is not MAJOR.MINOR.PATCH")
    expected_dir = f"vyom-{version}"
    # The name as given (abspath handles "." and a trailing slash without following symlinks) and the real name.
    for label, name in (("bundle directory", Path(os.path.abspath(bundle)).name),
                        ("bundle directory (symlinks resolved)", bundle.resolve().name)):
        if name != expected_dir:
            raise VerifyError(
                f"{label} name {name!r} does not match the signed version {version} (expected {expected_dir!r})"
            )
    if expect_version is not None and version != expect_version:
        raise VerifyError(f"version mismatch: bundle is signed as {version}, --expect-version is {expect_version!r}")
    check_meta_files(meta, bundle, entries)
    return version


def check_meta_files(meta: dict, bundle: Path, entries: list[tuple[str, str]]) -> None:
    """release.json's files[] is what users copy into `xlm --sha256` and what mirrors republish, so it must describe
    exactly the verified files: same names as SHA256SUMS (minus release.json itself), same digests, real sizes."""
    files = meta.get("files")
    if not isinstance(files, list):
        raise VerifyError(f'{META_NAME} has no "files" list')
    expected = {name: digest for name, digest in entries if name != META_NAME}
    seen: set[str] = set()
    for i, f in enumerate(files):
        if not isinstance(f, dict) or set(f) != {"name", "size", "sha256"}:
            raise VerifyError(f"{META_NAME} files[{i}] must have exactly name, size, and sha256")
        name, size, digest = f["name"], f["size"], f["sha256"]
        if not isinstance(name, str) or name not in expected:
            raise VerifyError(f"{META_NAME} files[{i}] names {name!r}, which is not a verified file in {SUMS_NAME}")
        if name in seen:
            raise VerifyError(f"{META_NAME} lists {name!r} twice")
        seen.add(name)
        if digest != expected[name]:
            raise VerifyError(f"{META_NAME} gives {name} sha256 {digest!r}, but {SUMS_NAME} verified {expected[name]}")
        actual_size = os.lstat(bundle / name).st_size
        if type(size) is not int or size != actual_size:
            raise VerifyError(f"{META_NAME} gives {name} size {size!r}, but the file is {actual_size} bytes")
    missing = sorted(set(expected) - seen)
    if missing:
        raise VerifyError(f"{META_NAME} files[] omits verified file(s): {', '.join(missing)}")


def verify(bundle: Path, allowed_signers: str, identity: str, expect_version: str | None = None) -> int:
    if not bundle.is_dir():
        raise VerifyError(f"bundle directory not found: {bundle}")
    for required in (SUMS_NAME, SIG_NAME):
        p = bundle / required
        if p.is_symlink() or not p.is_file():
            raise VerifyError(f"{required} missing or not a regular file in {bundle}")
    if not os.path.isfile(allowed_signers):
        raise VerifyError(f"--allowed-signers file not found: {allowed_signers}")

    # Read once: the exact bytes verified are the bytes parsed and checked.
    sums = (bundle / SUMS_NAME).read_bytes()
    sig_detail = verify_signature(bundle, sums, allowed_signers, identity)
    print(f"OK    signature: {sig_detail}")

    entries = parse_sums(sums)
    listed = {name for name, _ in entries}
    if META_NAME not in listed:
        raise VerifyError(f"{META_NAME} is not listed in {SUMS_NAME}, so the version is not signed")
    failures = 0
    meta_bytes: bytes | None = None

    for name, expected in entries:
        p = bundle / name
        try:
            st = os.lstat(p)
        except FileNotFoundError:
            print(f"FAIL  {name}: listed file missing")
            failures += 1
            continue
        if not stat.S_ISREG(st.st_mode):
            print(f"FAIL  {name}: listed file is not a regular file")
            failures += 1
            continue
        if name == META_NAME:
            # Hash and parse the same in-memory bytes, so the JSON checked is the JSON that was hashed.
            with open(p, "rb") as f:
                data = f.read(META_MAX_BYTES + 1)
            if len(data) > META_MAX_BYTES:
                print(f"FAIL  {name}: larger than {META_MAX_BYTES} bytes")
                failures += 1
                continue
            actual = hashlib.sha256(data).hexdigest()
            if actual == expected:
                meta_bytes = data
        else:
            actual = sha256_path(p)
        if actual != expected:
            print(f"FAIL  {name}: hash mismatch (expected {expected}, got {actual})")
            failures += 1
        else:
            print(f"OK    {name}: {actual}")

    for entry in sorted(os.listdir(bundle)):
        if entry not in listed and entry not in ALLOWED_UNLISTED:
            print(f"FAIL  {entry}: unlisted extra file")
            failures += 1

    if failures:
        print(f"FAILED: {failures} problem(s); do not use this bundle", file=sys.stderr)
        return 1
    if meta_bytes is None:  # unreachable: release.json is listed and every hash matched; fail closed regardless
        raise VerifyError(f"internal error: {META_NAME} bytes were not captured")
    version = check_meta(meta_bytes, bundle, expect_version, entries)
    print(f"version: {version}")
    print(f"PASSED: signature valid, {len(entries)} files match {SUMS_NAME}, version {version}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m release.verify_release", description=__doc__.splitlines()[0])
    ap.add_argument("bundle", help="Bundle directory (vyom-<version>/)")
    ap.add_argument("--allowed-signers", required=True, help="ssh-keygen allowed_signers file")
    ap.add_argument("--identity", required=True, help="Signer identity in the allowed_signers file")
    ap.add_argument("--expect-version", help="Fail unless the signed version is exactly this (recommended)")
    args = ap.parse_args(argv)
    try:
        return verify(Path(args.bundle), args.allowed_signers, args.identity, args.expect_version)
    except VerifyError as e:
        print(f"FAIL  {e}", file=sys.stderr)
        print("FAILED: do not use this bundle", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
