"""Tests for Contract R1 (signed release bundles).

Run from the repo root:
    .venv/bin/python -m unittest -v release/test_release.py

All signing keys are throwaway ed25519 keys generated inside a tempfile.TemporaryDirectory() and deleted with it.
Every subprocess runs with HOME pointed at that temp dir and SSH_AUTH_SOCK removed, so ssh-keygen can never fall back
to a default path under the real home directory or talk to the user's agent.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from runtime.export import export_vocab, export_xlm, make_random, make_synthetic_tokenizer, sha256_file  # noqa: E402

RUNTIME_BIN = REPO_ROOT / "runtime" / "xlm"
IDENTITY = "release-test@xlm.invalid"
NAMESPACE = "vyom-release"
VERSION = "0.1.0"
# Tiny shape from runtime/test_runtime.py (dim 24, 2 layers, 2 heads, ffn 36), with vocab 272 = 256 bytes + 16
# specials so make_synthetic_tokenizer can build a real .vocab v2 for the same model.
TINY_CFG = {
    "dim": 24,
    "n_layers": 2,
    "n_heads": 2,
    "ffn_dim": 36,
    "vocab_size": 272,
    "max_seq": 64,
    "norm_eps": 1e-5,
    "rope_base": 10000.0,
}
HASH_LINE_RE = re.compile(r"model sha256 \(pass to runtime --sha256\): ([0-9a-f]{64})")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class ReleaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._td = tempfile.TemporaryDirectory(prefix="r1_release_test_")
        cls.tmp = Path(cls._td.name)
        cls.env = dict(os.environ)
        cls.env["HOME"] = str(cls.tmp / "home")
        cls.env.pop("SSH_AUTH_SOCK", None)
        (cls.tmp / "home").mkdir()

        keys = cls.tmp / "keys"
        keys.mkdir(mode=0o700)
        cls.key = keys / "signer"
        cls.other_key = keys / "other"
        for k, comment in ((cls.key, IDENTITY), (cls.other_key, "other@xlm.invalid")):
            cls.keygen(["-q", "-t", "ed25519", "-N", "", "-C", comment, "-f", str(k)])

        cls.allowed = cls.tmp / "allowed_signers"
        cls.allowed.write_text(cls.allowed_line(cls.key.with_suffix(".pub")))
        cls.allowed_wrong_key = cls.tmp / "allowed_signers_wrong_key"
        cls.allowed_wrong_key.write_text(cls.allowed_line(cls.other_key.with_suffix(".pub")))

        inputs = cls.tmp / "inputs"
        inputs.mkdir()
        cls.vocab = export_vocab(make_synthetic_tokenizer(TINY_CFG["vocab_size"]), inputs / "tiny.vocab")
        cls.model = export_xlm(
            make_random(seed=2026, config=TINY_CFG), inputs / "tiny.xlm", vocab_sha256=sha256_file(cls.vocab)
        )
        cls.card = inputs / "MODEL_CARD.md"
        cls.card.write_text("# Tiny test model\n\nRandom weights. Not for use.\n")
        cls.extra = inputs / "LICENSE.txt"
        cls.extra.write_text("test license text\n")

        cls.out = cls.tmp / "out_base"
        cls.make_result = cls.make(cls.base_args(cls.out))
        cls.bundle = cls.out / f"vyom-{VERSION}"
        cls.case_counter = 0

    @classmethod
    def tearDownClass(cls) -> None:
        cls._td.cleanup()

    # ---------------- helpers ----------------

    @classmethod
    def keygen(cls, args: list[str], **kw) -> subprocess.CompletedProcess:
        kw.setdefault("stdin", subprocess.DEVNULL)
        res = subprocess.run(
            ["ssh-keygen", *args], env=cls.env, capture_output=True, timeout=60, check=False, **kw
        )
        assert res.returncode == 0, f"ssh-keygen {args} failed: {res.stderr!r}"
        return res

    @staticmethod
    def allowed_line(pub: Path) -> str:
        key_type, blob = pub.read_text().split()[:2]
        return f'{IDENTITY} namespaces="{NAMESPACE}" {key_type} {blob}\n'

    @classmethod
    def base_args(cls, out: Path) -> list[str]:
        return [
            "--model", str(cls.model), "--vocab", str(cls.vocab), "--card", str(cls.card),
            "--version", VERSION, "--out", str(out), "--key", str(cls.key), "--extra", str(cls.extra),
        ]

    @classmethod
    def make(cls, args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "release.make_release", *args],
            cwd=REPO_ROOT, env=cls.env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=60, check=False,
        )

    def verify(self, bundle: Path, allowed: Path | None = None, identity: str = IDENTITY, *extra: str):
        return subprocess.run(
            [sys.executable, "-m", "release.verify_release", str(bundle),
             "--allowed-signers", str(allowed or self.allowed), "--identity", identity, *extra],
            cwd=REPO_ROOT, env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=60, check=False,
        )

    def fresh_out(self) -> Path:
        type(self).case_counter += 1
        return self.tmp / f"out_{type(self).case_counter}"

    def copy_bundle(self, dirname: str = f"vyom-{VERSION}") -> Path:
        dst = self.fresh_out() / dirname
        shutil.copytree(self.bundle, dst, symlinks=True)
        return dst

    def replace_meta_and_resign(self, bundle: Path, meta_bytes: bytes) -> None:
        """Write new release.json bytes, update its SHA256SUMS line, and re-sign with the real test key."""
        (bundle / "release.json").write_bytes(meta_bytes)
        lines = (bundle / "SHA256SUMS").read_bytes().splitlines(keepends=True)
        new = [f"{sha256_bytes(meta_bytes)}  release.json\n".encode() if ln.endswith(b"  release.json\n") else ln
               for ln in lines]
        self.assertNotEqual(new, lines)
        self.resign(bundle, b"".join(new))

    @property
    def n_sums(self) -> int:
        """Number of lines in the base SHA256SUMS (4 inputs + release.json)."""
        return len(self.bundle.joinpath("SHA256SUMS").read_bytes().splitlines())

    def resign(self, bundle: Path, sums: bytes, namespace: str = NAMESPACE, key: Path | None = None) -> None:
        (bundle / "SHA256SUMS").write_bytes(sums)
        (bundle / "SHA256SUMS.sig").unlink(missing_ok=True)
        self.keygen(["-Y", "sign", "-f", str(key or self.key), "-n", namespace, "SHA256SUMS"], cwd=bundle)

    def assert_fail(self, res: subprocess.CompletedProcess, message: str) -> None:
        self.assertNotEqual(res.returncode, 0, f"expected failure; stdout={res.stdout!r} stderr={res.stderr!r}")
        self.assertEqual(res.returncode, 1, f"stderr={res.stderr!r}")
        self.assertIn(message, res.stdout + res.stderr)

    def assert_make_refused(self, args: list[str], out: Path, message: str) -> None:
        res = self.make(args)
        self.assert_fail(res, message)
        self.assertTrue(res.stderr.startswith("error: "), res.stderr)
        self.assertFalse(os.path.lexists(out), "a refused run must not leave --out behind")

    def args_with(self, out: Path, **over: str) -> list[str]:
        args = self.base_args(out)
        for flag, value in over.items():
            i = args.index("--" + flag)
            args[i + 1] = value
        return args

    # ---------------- 1. happy path ----------------

    def test_happy_path(self) -> None:
        res = self.make_result
        self.assertEqual(res.returncode, 0, res.stderr)
        names = sorted(["tiny.xlm", "tiny.vocab", "MODEL_CARD.md", "LICENSE.txt"])
        self.assertEqual(
            sorted(os.listdir(self.bundle)), sorted(names + ["SHA256SUMS", "SHA256SUMS.sig", "release.json"])
        )
        self.assertEqual(os.listdir(self.out), [f"vyom-{VERSION}"])

        # Exact sha256sum format, sorted by name, computed independently here. Revision 1: release.json is listed.
        signed = sorted(names + ["release.json"])
        expected = "".join(f"{sha256_bytes((self.bundle / n).read_bytes())}  {n}\n" for n in signed)
        self.assertEqual((self.bundle / "SHA256SUMS").read_text(), expected)
        for src in (self.model, self.vocab, self.card, self.extra):
            self.assertEqual((self.bundle / src.name).read_bytes(), src.read_bytes())

        meta = json.loads((self.bundle / "release.json").read_text())
        self.assertEqual(meta["version"], VERSION)
        self.assertEqual(meta["namespace"], NAMESPACE)
        self.assertRegex(meta["build_time_utc"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        fp = self.keygen(["-l", "-f", str(self.key.with_suffix(".pub"))]).stdout.decode()
        self.assertEqual(meta["public_key_fingerprint"], fp.split()[1])
        self.assertTrue(meta["public_key_fingerprint"].startswith("SHA256:"))
        self.assertEqual(
            [(f["name"], f["size"], f["sha256"]) for f in meta["files"]],
            [(n, (self.bundle / n).stat().st_size, sha256_bytes((self.bundle / n).read_bytes())) for n in names],
        )
        # Never the key itself: no private-key armor and no public-key blob anywhere in the bundle or stdout.
        pub_blob = self.key.with_suffix(".pub").read_text().split()[1]
        for n in os.listdir(self.bundle):
            data = (self.bundle / n).read_bytes()
            self.assertNotIn(b"PRIVATE KEY", data, n)
            self.assertNotIn(pub_blob.encode(), data, n)
        self.assertNotIn(pub_blob, res.stdout + res.stderr)

        m = HASH_LINE_RE.search(res.stdout)
        self.assertIsNotNone(m, res.stdout)
        self.assertEqual(m.group(1), sha256_bytes((self.bundle / "tiny.xlm").read_bytes()))
        self.assertIn("python -m release.verify_release", res.stdout)

        v = self.verify(self.bundle)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        for n in signed:
            self.assertRegex(v.stdout, rf"(?m)^OK    {re.escape(n)}: [0-9a-f]{{64}}$")
        self.assertRegex(v.stdout, rf"(?m)^version: {re.escape(VERSION)}$")
        self.assertIn(f"PASSED: signature valid, 5 files match SHA256SUMS, version {VERSION}", v.stdout)
        self.assertIn(f"--expect-version {VERSION}", res.stdout)

    def test_no_extra_and_shasum_compatible(self) -> None:
        out = self.fresh_out()
        args = self.base_args(out)
        del args[-2:]  # drop --extra
        res = self.make(args)
        self.assertEqual(res.returncode, 0, res.stderr)
        bundle = out / f"vyom-{VERSION}"
        self.assertEqual(self.verify(bundle).returncode, 0)
        # SHA256SUMS is accepted by the stock macOS checker too.
        chk = subprocess.run(["shasum", "-a", "256", "-c", "SHA256SUMS"], cwd=bundle, env=self.env,
                             stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

    # ---------------- 2a. verify_release fail-closed ----------------

    def test_tampered_byte_in_each_file(self) -> None:
        for name in ("tiny.xlm", "tiny.vocab", "MODEL_CARD.md", "LICENSE.txt", "release.json"):
            with self.subTest(file=name):
                b = self.copy_bundle()
                data = bytearray((b / name).read_bytes())
                data[len(data) // 2] ^= 0x01
                (b / name).write_bytes(bytes(data))
                res = self.verify(b)
                self.assert_fail(res, f"FAIL  {name}: hash mismatch")
                self.assertEqual(res.stdout.count("FAIL"), 1, res.stdout)

    def test_tampered_sha256sums(self) -> None:
        b = self.copy_bundle()
        data = bytearray((b / "SHA256SUMS").read_bytes())
        data[0] = ord("0") if data[0] != ord("0") else ord("1")
        (b / "SHA256SUMS").write_bytes(bytes(data))
        self.assert_fail(self.verify(b), "bad signature on SHA256SUMS")

    def test_tampered_signature(self) -> None:
        b = self.copy_bundle()
        sig = (b / "SHA256SUMS.sig").read_text().splitlines()
        mid = len(sig) // 2
        sig[mid] = sig[mid][:10] + ("A" if sig[mid][10] != "A" else "B") + sig[mid][11:]
        (b / "SHA256SUMS.sig").write_text("\n".join(sig) + "\n")
        self.assert_fail(self.verify(b), "bad signature on SHA256SUMS")

    def test_wrong_signer_key(self) -> None:
        # Bundle signed by the real key, allowed_signers names the other key for this identity.
        self.assert_fail(self.verify(self.bundle, allowed=self.allowed_wrong_key), "bad signature on SHA256SUMS")
        # And the converse: a bundle re-signed by an attacker's key against the published allowed_signers.
        b = self.copy_bundle()
        self.resign(b, (b / "SHA256SUMS").read_bytes(), key=self.other_key)
        self.assert_fail(self.verify(b), "bad signature on SHA256SUMS")

    def test_wrong_identity(self) -> None:
        self.assert_fail(self.verify(self.bundle, identity="someone-else@xlm.invalid"),
                         "bad signature on SHA256SUMS")

    def test_wrong_namespace(self) -> None:
        b = self.copy_bundle()
        self.resign(b, (b / "SHA256SUMS").read_bytes(), namespace="file")
        self.assert_fail(self.verify(b), "bad signature on SHA256SUMS")

    def test_extra_file(self) -> None:
        for extra in ("evil.bin", ".hidden", "subdir"):
            with self.subTest(extra=extra):
                b = self.copy_bundle()
                if extra == "subdir":
                    (b / extra).mkdir()
                else:
                    (b / extra).write_bytes(b"x")
                self.assert_fail(self.verify(b), f"FAIL  {extra}: unlisted extra file")

    def test_missing_file(self) -> None:
        b = self.copy_bundle()
        (b / "tiny.vocab").unlink()
        self.assert_fail(self.verify(b), "FAIL  tiny.vocab: listed file missing")

    def test_listed_file_is_symlink(self) -> None:
        b = self.copy_bundle()
        target = self.tmp / "outside_card.md"
        shutil.copyfile(b / "MODEL_CARD.md", target)
        (b / "MODEL_CARD.md").unlink()
        (b / "MODEL_CARD.md").symlink_to(target)
        self.assert_fail(self.verify(b), "FAIL  MODEL_CARD.md: listed file is not a regular file")

    def test_missing_signature_or_sums(self) -> None:
        for name in ("SHA256SUMS.sig", "SHA256SUMS"):
            with self.subTest(missing=name):
                b = self.copy_bundle()
                (b / name).unlink()
                self.assert_fail(self.verify(b), f"{name} missing or not a regular file")

    def test_path_traversal(self) -> None:
        h = "0" * 64
        for bad in ("../escape.bin", "sub/file.bin", "..", "a..b", "back\\slash"):
            with self.subTest(name=bad):
                b = self.copy_bundle()
                sums = (b / "SHA256SUMS").read_bytes() + f"{h}  {bad}\n".encode()
                self.resign(b, sums)
                self.assert_fail(self.verify(b), f"path traversal in SHA256SUMS line {self.n_sums + 1}")

    def test_duplicate_entry(self) -> None:
        b = self.copy_bundle()
        lines = (b / "SHA256SUMS").read_bytes().splitlines(keepends=True)
        self.resign(b, b"".join(lines + [lines[0]]))
        self.assert_fail(self.verify(b), f"duplicate entry in SHA256SUMS line {self.n_sums + 1}")

    def test_malformed_lines(self) -> None:
        good = self.bundle.joinpath("SHA256SUMS").read_bytes()
        first = good.splitlines()[0]
        h, name = first.split(b"  ", 1)
        cases = {
            "uppercase_hex": h.upper() + b"  " + name + b"\n",
            "one_space": h + b" " + name + b"\n",
            "binary_marker": h + b" *" + name + b"\n",
            "short_hash": h[:63] + b"  " + name + b"\n",
            "crlf": h + b"  " + name + b"\r\n",
            "blank_line": b"\n",
            "no_name": h + b"  \n",
        }
        for label, line in cases.items():
            with self.subTest(case=label):
                b = self.copy_bundle()
                self.resign(b, good + line)
                self.assert_fail(self.verify(b), f"malformed SHA256SUMS line {self.n_sums + 1}")
        with self.subTest(case="missing_final_newline"):
            b = self.copy_bundle()
            self.resign(b, good[:-1])
            self.assert_fail(self.verify(b), f"malformed SHA256SUMS line {self.n_sums}: missing final newline")
        with self.subTest(case="empty"):
            b = self.copy_bundle()
            self.resign(b, b"")
            self.assert_fail(self.verify(b), "malformed SHA256SUMS: file is empty")
        # Revision 1: release.json is now a listed file; SHA256SUMS and its signature still may not list themselves.
        for meta in ("SHA256SUMS", "SHA256SUMS.sig"):
            with self.subTest(case="lists_metadata", name=meta):
                b = self.copy_bundle()
                self.resign(b, good + h + b"  " + meta.encode() + b"\n")
                self.assert_fail(self.verify(b), f"lists bundle metadata file '{meta}'")

    # ---------------- 2c. Revision 1: the signature covers the version ----------------

    def test_relabel_attack(self) -> None:
        # Rook's attack: copy the signed 0.1.0 bundle to vyom-2.0.0 and edit release.json to say 2.0.0.
        b = self.copy_bundle("vyom-2.0.0")
        meta = json.loads((b / "release.json").read_text())
        meta["version"] = "2.0.0"
        (b / "release.json").write_text(json.dumps(meta, indent=2) + "\n")
        for extra in ((), ("--expect-version", "2.0.0")):
            with self.subTest(extra=extra):
                res = self.verify(b, None, IDENTITY, *extra)
                self.assert_fail(res, "FAIL  release.json: hash mismatch")
                self.assertNotIn("version:", res.stdout)
                self.assertNotIn("PASSED", res.stdout)

    def test_files_list_must_match_verified_bytes(self) -> None:
        # Review attack: rewrite files[] (signed, but never compared with the bytes), regenerate SHA256SUMS, re-sign.
        # files[] is what users paste into `xlm --sha256`, so every way it can disagree with the bundle must fail.
        base = json.loads((self.bundle / "release.json").read_text())
        first = base["files"][0]["name"]

        def mutate(fn):
            m = json.loads(json.dumps(base))
            fn(m)
            return m

        cases = {
            "all_zero_hashes": (mutate(lambda m: [f.update(sha256="0" * 64, size=1) for f in m["files"]]),
                                f"gives {first} sha256"),
            "wrong_size": (mutate(lambda m: m["files"][0].update(size=m["files"][0]["size"] + 1)),
                           f"gives {first} size"),
            "bool_size": (mutate(lambda m: m["files"][0].update(size=True)), f"gives {first} size"),
            "omitted_file": (mutate(lambda m: m["files"].pop()), "omits verified file"),
            "duplicate": (mutate(lambda m: m["files"].append(dict(m["files"][0]))), "twice"),
            "unknown_name": (mutate(lambda m: m["files"][0].update(name="other.xlm")), "not a verified file"),
            "lists_itself": (mutate(lambda m: m["files"].append(
                {"name": "release.json", "size": 1, "sha256": "0" * 64})), "not a verified file"),
            "extra_key": (mutate(lambda m: m["files"][0].update(url="https://x")), "exactly name, size, and sha256"),
            "no_files": (mutate(lambda m: m.pop("files")), 'has no "files" list'),
        }
        for label, (meta, message) in cases.items():
            with self.subTest(case=label):
                b = self.copy_bundle()
                self.replace_meta_and_resign(b, (json.dumps(meta, indent=2) + "\n").encode())
                res = self.verify(b, None, IDENTITY, "--expect-version", VERSION)
                self.assert_fail(res, message)
                self.assertNotIn("PASSED", res.stdout)

    def test_renamed_dir(self) -> None:
        # Directory renamed, release.json untouched: the signed version no longer matches the name.
        for dirname in ("vyom-2.0.0", "vyom-0.1.0-final", "0.1.0"):
            with self.subTest(dirname=dirname):
                res = self.verify(self.copy_bundle(dirname))
                self.assert_fail(res, f"bundle directory name '{dirname}' does not match the signed version "
                                      f"{VERSION} (expected 'vyom-{VERSION}')")
                self.assertNotIn("version:", res.stdout)
        with self.subTest(case="symlink_named_as_other_version"):
            link = self.fresh_out()
            link.mkdir()
            (link / "vyom-2.0.0").symlink_to(self.bundle, target_is_directory=True)
            self.assert_fail(self.verify(link / "vyom-2.0.0"), "bundle directory name 'vyom-2.0.0' does not match")
        with self.subTest(case="symlink_to_misnamed_dir"):
            real = self.copy_bundle("renamed")
            (real.parent / f"vyom-{VERSION}").symlink_to(real, target_is_directory=True)
            self.assert_fail(self.verify(real.parent / f"vyom-{VERSION}"),
                             "bundle directory (symlinks resolved) name 'renamed' does not match")

    def test_meta_dropped_from_sums_and_resigned(self) -> None:
        # Signed by the real key, but SHA256SUMS no longer lists release.json: the version is unsigned.
        b = self.copy_bundle()
        lines = (b / "SHA256SUMS").read_bytes().splitlines(keepends=True)
        kept = [ln for ln in lines if not ln.endswith(b"  release.json\n")]
        self.assertEqual(len(kept), len(lines) - 1)
        self.resign(b, b"".join(kept))
        res = self.verify(b)
        self.assert_fail(res, "release.json is not listed in SHA256SUMS, so the version is not signed")
        self.assertNotIn("PASSED", res.stdout)
        # Same, with release.json also deleted (an R1-original-style bundle with no metadata at all).
        (b / "release.json").unlink()
        self.assert_fail(self.verify(b), "release.json is not listed in SHA256SUMS")

    def test_expect_version(self) -> None:
        ok = self.verify(self.bundle, None, IDENTITY, "--expect-version", VERSION)
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        self.assertRegex(ok.stdout, rf"(?m)^version: {re.escape(VERSION)}$")
        for wrong in ("2.0.0", "0.1.1", "v0.1.0", "0.1", ""):
            with self.subTest(expect=wrong):
                res = self.verify(self.bundle, None, IDENTITY, "--expect-version", wrong)
                self.assert_fail(res, f"version mismatch: bundle is signed as {VERSION}, --expect-version is "
                                      f"{wrong!r}")
                self.assertNotIn("version:", res.stdout)

    def test_bad_meta_validly_signed(self) -> None:
        # release.json content problems that get past the signature and hashes (re-signed with the real key).
        meta = json.loads(self.bundle.joinpath("release.json").read_text())
        no_version = {k: v for k, v in meta.items() if k != "version"}
        cases = {
            "not_json": (b"{not json\n", "release.json is not valid JSON"),
            "not_utf8": (b'{"version": "\xff"}\n', "release.json is not valid JSON"),
            "array": (b"[]\n", 'release.json has no "version"'),
            "missing_version": (json.dumps(no_version).encode(), 'release.json has no "version"'),
            "version_not_string": (json.dumps({**meta, "version": 1}).encode(),
                                   "release.json version 1 is not MAJOR.MINOR.PATCH"),
            "version_not_semver": (json.dumps({**meta, "version": "../0.1.0"}).encode(),
                                   "release.json version '../0.1.0' is not MAJOR.MINOR.PATCH"),
        }
        for label, (data, message) in cases.items():
            with self.subTest(case=label):
                b = self.copy_bundle()
                self.replace_meta_and_resign(b, data)
                res = self.verify(b)
                self.assert_fail(res, message)
                self.assertIn("OK    release.json:", res.stdout)  # hashes passed; the content check failed
                self.assertNotIn("version:", res.stdout)

    # ---------------- 2b. make_release fail-closed ----------------

    def test_existing_out(self) -> None:
        out = self.fresh_out()
        out.mkdir()
        res = self.make(self.base_args(out))
        self.assert_fail(res, "--out already exists (refusing to overwrite)")
        self.assertEqual(os.listdir(out), [], "existing --out must be left untouched")
        dangling = self.fresh_out()
        dangling.symlink_to(self.tmp / "does_not_exist")
        self.assert_fail(self.make(self.base_args(dangling)), "--out already exists (refusing to overwrite)")

    def test_symlinked_input(self) -> None:
        for flag, src in (("model", self.model), ("vocab", self.vocab), ("card", self.card), ("extra", self.extra)):
            with self.subTest(input=flag):
                link = self.tmp / f"link_{flag}_{src.name}"
                link.unlink(missing_ok=True)
                link.symlink_to(src)
                out = self.fresh_out()
                self.assert_make_refused(self.args_with(out, **{flag: str(link)}), out,
                                         f"--{flag} input is a symlink (refusing)")

    def test_missing_and_non_regular_input(self) -> None:
        out = self.fresh_out()
        self.assert_make_refused(self.args_with(out, vocab=str(self.tmp / "nope.vocab")), out,
                                 "--vocab input is missing")
        out = self.fresh_out()
        self.assert_make_refused(self.args_with(out, card=str(self.tmp / "inputs")), out,
                                 "--card input is not a regular file")

    def test_non_xlm_model(self) -> None:
        for label, data in (("card_as_model", None), ("empty", b""), ("near_miss", b"XLM2" + b"\0" * 252)):
            with self.subTest(case=label):
                if data is None:
                    path = self.card
                else:
                    path = self.tmp / f"{label}.xlm"
                    path.write_bytes(data)
                out = self.fresh_out()
                self.assert_make_refused(self.args_with(out, model=str(path)), out, "--model is not an .xlm file")

    def test_bad_version(self) -> None:
        for bad in ("1.0", "v1.0.0", "01.0.0", "1.0.0-rc1", "1.0.0\n", "1.0.0.0", "1.a.0", "", "١.0.0"):
            with self.subTest(version=bad):
                out = self.fresh_out()
                self.assert_make_refused(self.args_with(out, version=bad), out,
                                         "--version must be MAJOR.MINOR.PATCH")

    def test_duplicate_basename_and_reserved_name(self) -> None:
        other_dir = self.tmp / "other_dir"
        other_dir.mkdir(exist_ok=True)
        dup = other_dir / self.card.name
        dup.write_text("same basename\n")
        out = self.fresh_out()
        self.assert_make_refused(self.args_with(out, extra=str(dup)), out,
                                 "two inputs share the basename 'MODEL_CARD.md'")
        for reserved in ("SHA256SUMS", "SHA256SUMS.sig", "release.json"):
            with self.subTest(reserved=reserved):
                p = other_dir / reserved
                p.write_text("x\n")
                out = self.fresh_out()
                self.assert_make_refused(self.args_with(out, extra=str(p)), out,
                                         f"input name '{reserved}' is reserved for bundle metadata")

    def test_bad_key(self) -> None:
        out = self.fresh_out()
        self.assert_make_refused(self.args_with(out, key=str(self.tmp / "no_such_key")), out, "--key not found")
        # A key path that exists but isn't a key: ssh-keygen refuses; no half bundle is left. Revision 1 computes the
        # fingerprint (ssh-keygen -l on the .pub) before signing, so a bad .pub fails there first ...
        fake = self.tmp / "keys" / "fake"
        fake.write_text("not a key\n")
        fake.with_suffix(".pub").write_text("not a key\n")
        out = self.fresh_out()
        self.assert_make_refused(self.args_with(out, key=str(fake)), out, "ssh-keygen -l failed")
        # ... and a bad private key next to a valid .pub still fails at the signing step.
        fake2 = self.tmp / "keys" / "fake2"
        fake2.write_text("not a key\n")
        shutil.copyfile(self.other_key.with_suffix(".pub"), fake2.with_suffix(".pub"))
        out = self.fresh_out()
        self.assert_make_refused(self.args_with(out, key=str(fake2)), out, "ssh-keygen -Y sign failed")

    # ---------------- 3. runtime check ----------------

    def test_runtime_sha256(self) -> None:
        if not (RUNTIME_BIN.is_file() and os.access(RUNTIME_BIN, os.X_OK)):
            self.skipTest(f"runtime binary {RUNTIME_BIN} is absent; build it with `make -C runtime`")
        m = HASH_LINE_RE.search(self.make_result.stdout)
        self.assertIsNotNone(m)
        model = self.bundle / "tiny.xlm"
        ok = subprocess.run([str(RUNTIME_BIN), str(model), "--sha256", m.group(1), "--ids", "1", "--steps", "1"],
                            env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                            check=False)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        wrong = ("0" if m.group(1)[0] != "0" else "1") + m.group(1)[1:]
        bad = subprocess.run([str(RUNTIME_BIN), str(model), "--sha256", wrong, "--ids", "1", "--steps", "1"],
                             env=self.env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60,
                             check=False)
        self.assertNotEqual(bad.returncode, 0)
        self.assertIn("SHA-256 mismatch", bad.stderr)


if __name__ == "__main__":
    unittest.main()
