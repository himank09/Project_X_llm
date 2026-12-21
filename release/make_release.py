"""Build a signed release bundle (Contract R1).

    python -m release.make_release --model <file.xlm> --vocab <file.vocab> --card <MODEL_CARD.md> \
        --version <MAJOR.MINOR.PATCH> --out <dir> --key <private key path> [--extra <file> ...]

Layout: <out>/vyom-<version>/{inputs..., release.json, SHA256SUMS, SHA256SUMS.sig}.
release.json is written before SHA256SUMS and listed in it, so the signature covers the version (Revision 1).
The private key path is only passed to `ssh-keygen`; this script never opens, prints, or copies the key.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

NAMESPACE = "vyom-release"
XLM_MAGIC = b"XLM1"  # runtime/FORMAT.md section 1.1, bytes 0..3
SUMS_NAME = "SHA256SUMS"
SIG_NAME = "SHA256SUMS.sig"
META_NAME = "release.json"
RESERVED_NAMES = frozenset({SUMS_NAME, SIG_NAME, META_NAME})
VERSION_RE = re.compile(r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)", re.ASCII)
_BAD_NAME_CHARS = ("/", "\\", "\n", "\r", "\0")


class ReleaseError(Exception):
    """A refusal with a user-facing message."""


def sha256_path(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def check_regular_input(label: str, path_str: str) -> Path:
    """Refuse a missing, symlinked, or non-regular input (lstat: symlinks are never followed)."""
    path = Path(path_str)
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        raise ReleaseError(f"{label} input is missing: {path}") from None
    if stat.S_ISLNK(st.st_mode):
        raise ReleaseError(f"{label} input is a symlink (refusing): {path}")
    if not stat.S_ISREG(st.st_mode):
        raise ReleaseError(f"{label} input is not a regular file: {path}")
    return path


def check_basename(label: str, path: Path) -> str:
    name = path.name
    if not name or name in (".", "..") or ".." in name or any(c in name for c in _BAD_NAME_CHARS):
        raise ReleaseError(f"{label} input has an unsupported file name: {name!r}")
    if name in RESERVED_NAMES:
        raise ReleaseError(f"{label} input name {name!r} is reserved for bundle metadata")
    return name


def check_xlm_magic(path: Path) -> None:
    with open(path, "rb") as f:
        head = f.read(len(XLM_MAGIC))
    if head != XLM_MAGIC:
        raise ReleaseError(
            f"--model is not an .xlm file (first bytes {head!r}, expected magic {XLM_MAGIC!r}): {path}"
        )


def run_ssh_keygen(args: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess:
    # stdin=DEVNULL: ssh-keygen must never wait on stdin. A passphrase prompt for an encrypted key
    # still works, because ssh-keygen reads passphrases from /dev/tty.
    try:
        return subprocess.run(
            ["ssh-keygen", *args],
            cwd=cwd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        raise ReleaseError("ssh-keygen not found on PATH") from None


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="python -m release.make_release", description=__doc__.splitlines()[0])
    ap.add_argument("--model", required=True, help="Model weights (.xlm)")
    ap.add_argument("--vocab", required=True, help="Vocabulary sidecar (.vocab)")
    ap.add_argument("--card", required=True, help="Model card (MODEL_CARD.md)")
    ap.add_argument("--version", required=True, help="Release version, MAJOR.MINOR.PATCH")
    ap.add_argument("--out", required=True, help="Output directory (must not exist)")
    ap.add_argument("--key", required=True, help="Private signing key path (passed to ssh-keygen only)")
    ap.add_argument("--extra", action="append", default=[], help="Extra file to bundle (repeatable)")
    return ap.parse_args(argv)


def build(args: argparse.Namespace) -> int:
    # ---- 1. Every refusal happens before anything is created. ----
    if not VERSION_RE.fullmatch(args.version):
        raise ReleaseError(f"--version must be MAJOR.MINOR.PATCH (e.g. 1.0.0), got {args.version!r}")

    inputs: list[tuple[str, Path]] = [
        ("--model", check_regular_input("--model", args.model)),
        ("--vocab", check_regular_input("--vocab", args.vocab)),
        ("--card", check_regular_input("--card", args.card)),
    ]
    inputs += [("--extra", check_regular_input("--extra", e)) for e in args.extra]

    check_xlm_magic(inputs[0][1])

    seen: dict[str, str] = {}
    for label, path in inputs:
        name = check_basename(label, path)
        if name in seen:
            raise ReleaseError(f"two inputs share the basename {name!r} ({seen[name]} and {label}: {path})")
        seen[name] = f"{label}: {path}"

    key = Path(args.key).absolute()
    pub = Path(str(key) + ".pub")
    # Existence only (never opened or read here): fail early with a clear message.
    if not os.path.lexists(key):
        raise ReleaseError(f"--key not found: {key}")
    if not os.path.lexists(pub):
        raise ReleaseError(f"public key not found next to --key (expected {pub})")

    out = Path(args.out)
    if os.path.lexists(out):
        raise ReleaseError(f"--out already exists (refusing to overwrite): {out}")

    # ---- 2..5. Build; on any failure remove the --out we created in this run. ----
    bundle = out / f"vyom-{args.version}"
    out.absolute().parent.mkdir(parents=True, exist_ok=True)
    try:
        os.mkdir(out)  # atomic: fails if something appeared at --out since the check above
    except FileExistsError:
        raise ReleaseError(f"--out already exists (refusing to overwrite): {out}") from None
    try:
        os.mkdir(bundle)
        files = []
        for _label, src in inputs:
            dst = bundle / src.name
            shutil.copyfile(src, dst, follow_symlinks=False)
            files.append({"name": src.name, "size": dst.stat().st_size, "sha256": sha256_path(dst)})
        files.sort(key=lambda f: f["name"])

        res = run_ssh_keygen(["-l", "-f", str(pub)])
        fp_line = res.stdout.strip()
        if res.returncode != 0 or not fp_line:
            raise ReleaseError(f"ssh-keygen -l failed on {pub} (exit {res.returncode}): {res.stderr.strip()}")
        fp_match = re.search(r"\bSHA256:[A-Za-z0-9+/=]+", fp_line)

        meta = {
            "format": 1,
            "version": args.version,
            "build_time_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "namespace": NAMESPACE,
            "public_key_fingerprint": fp_match.group(0) if fp_match else None,
            "public_key_fingerprint_line": fp_line,
            "files": files,
        }
        # release.json first, then SHA256SUMS listing it: the signature covers the version. release.json holds no
        # hash of itself and nothing derived from SHA256SUMS (its file list is the bundled inputs only).
        (bundle / META_NAME).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        listed = files + [{"name": META_NAME, "sha256": sha256_path(bundle / META_NAME)}]
        listed.sort(key=lambda f: f["name"])
        sums = "".join(f"{f['sha256']}  {f['name']}\n" for f in listed)
        (bundle / SUMS_NAME).write_bytes(sums.encode("utf-8"))

        res = run_ssh_keygen(["-Y", "sign", "-f", str(key), "-n", NAMESPACE, SUMS_NAME], cwd=bundle)
        if res.returncode != 0 or not (bundle / SIG_NAME).is_file():
            raise ReleaseError(f"ssh-keygen -Y sign failed (exit {res.returncode}): {res.stderr.strip()}")
    except BaseException:
        shutil.rmtree(out, ignore_errors=True)
        raise

    # ---- 6. Tell the user how to verify. ----
    xlm_sha = next(f["sha256"] for f in files if f["name"] == inputs[0][1].name)
    print(f"bundle: {bundle}")
    print(
        f"signed {SUMS_NAME} ({len(listed)} files incl. {META_NAME}, version {args.version}) with namespace "
        f"{NAMESPACE}, key {meta['public_key_fingerprint']}"
    )
    print("verify with:")
    print(
        f"  python -m release.verify_release {bundle} --allowed-signers <allowed_signers> "
        f"--identity <signer identity> --expect-version {args.version}"
    )
    print("or, without this repo (does not detect extra unlisted files; check the version in release.json by hand):")
    print(
        f"  cd {bundle} && ssh-keygen -Y verify -f <allowed_signers> -I <signer identity> -n {NAMESPACE} "
        f"-s {SIG_NAME} < {SUMS_NAME} && shasum -a 256 -c {SUMS_NAME}"
    )
    print(f"model sha256 (pass to runtime --sha256): {xlm_sha}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return build(args)
    except ReleaseError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
