"""One-command post-training report (Contract P1): numbers for MODEL_CARD.md "Measured resource use",
measured on real trained weights and on the machine this runs on.

    python -m release.post_train_report --run runs/<run> --snapshot <step_N|best> \
        --tokenizer data/shards/tokenizer.json --out <new dir> [--q4-min-cosine X] [--threads N]

Steps (each fails closed; nothing is reported from a partial step):
  1. Export with the existing tool: `python -m export.export_model` as a subprocess into <out>/export, with
     --quant f32,q8 (plus q4 when --q4-min-cosine is given). A failed export stops this tool with the export's exit
     code and its stderr tail. The export runs under `nice -n 19` so it yields CPU to a concurrent training run;
     its own runtime calls don't take --threads (DECISIONS.md P1).
  2. Peak RSS of each exported .xlm with runtime.rss_check.peak_kib (imported, not copied), for the same two cases
     as rss_check: a 1-token run and a 1000-token-context run.
  3. Decode speed: the runtime with --bench, a fixed 64-token-id prompt, 64 steps, --threads N; median, min, and max
     over 5 runs of decode tokens/s and first-token latency.
  4. Accuracy (max abs logit diff, top-1 agreement, min cosine) parsed from the export's own MANIFEST.json parity
     block, never recomputed; a missing or non-finite value fails the run.
  5. Hardware: OS, machine, CPU brand, core count, and total RAM of this machine.
Outputs <out>/post_train_report.json and <out>/post_train_report.md, written last. Refuses an existing <out> and an
<out> inside the run dir. On failure <out> keeps the export logs (and any finished export) but no report.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import platform
import re
import shlex
import shutil
import signal
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime.rss_check import peak_kib  # noqa: E402

XLM = ROOT / "runtime" / "xlm"
QUANTS = ("f32", "q8", "q4")
PARITY_KEYS = ("max_abs_logit_diff", "top1_agreement", "min_cosine")
BENCH_PROMPT_LEN = 64
BENCH_STEPS = 64
BENCH_RUNS = 5
RSS_CTX_LEN = 1000  # rss_check's "ctx1000" case: 1000 prompt ids, 4 steps
RSS_CTX_STEPS = 4
EXPORT_NICE = 19
EXPORT_TIMEOUT_S = 1800  # f32,q8,q4 of the 110M step-100 snapshot took 29 s on an M6; far above 2x that
RUNTIME_TIMEOUT_S = 600
BENCH_KEYS = ("threads", "init_ms", "prompt_tok0_ms", "prefill_ms", "decode_ms", "avg_tok_s")
BUSY_LOAD = 1.0  # 1-min load average at start at or above this gets a warning on the speed numbers


class ReportError(RuntimeError):
    pass


class ExportFailed(RuntimeError):
    def __init__(self, rc: int, tail: str):
        super().__init__(f"export failed with exit code {rc}")
        self.rc, self.tail = rc, tail


def log(msg: str) -> None:
    print(f"[post_train_report] {msg}", flush=True)


def prompt_ids(vocab_size: int, n: int) -> str:
    """Same deterministic id sequence as runtime/rss_check.py's 1000-token prompt (no id 0)."""
    return ",".join(str(1 + (i * 7919) % (vocab_size - 1)) for i in range(n))


def finite_number(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def parse_quants(quant_arg: str, q4_min_cosine: float | None) -> list[str]:
    quants = [q.strip() for q in quant_arg.split(",") if q.strip()]
    bad = [q for q in quants if q not in QUANTS]
    if bad or not quants or len(set(quants)) != len(quants):
        raise ReportError(f"--quant {quant_arg!r}: expected a comma list of distinct values from {', '.join(QUANTS)}")
    if q4_min_cosine is not None:
        if not math.isfinite(q4_min_cosine):
            raise ReportError("--q4-min-cosine must be a finite number")
        if "q4" not in quants:
            quants.append("q4")
    if "q4" in quants and q4_min_cosine is None:  # export_model's own rule, checked before anything is created
        raise ReportError("q4 needs an explicit acceptance threshold (--q4-min-cosine); contract W3 sets none, "
                          "so it's decided after seeing real-model numbers")
    return quants


def resolve_snapshot(run_dir: Path, snapshot: str) -> tuple[str, Path, str, str]:
    """(name, path, sha256, sha_source). Reads only; the export re-verifies the hash against the sidecar."""
    snaps = run_dir / "snapshots"
    name = snapshot
    if snapshot == "best":
        bj = snaps / "best.json"
        if not bj.is_file():
            raise ReportError(f"{bj} not found; pass --snapshot step_N instead")
        name = json.loads(bj.read_text())["file"]
    stem = name[: -len(".safetensors")] if name.endswith(".safetensors") else name
    path = snaps / f"{stem}.safetensors"
    if not path.is_file():
        raise ReportError(f"snapshot not found: {path}")
    side = snaps / f"{stem}.sha256"
    if side.is_file():
        sha, source = side.read_text().split()[0].lower(), "sidecar"
    else:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        sha, source = h.hexdigest(), "computed"
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise ReportError(f"{side}: not a SHA-256 hex digest")
    return stem, path, sha, source


def _cmd_out(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        raise ReportError(f"{' '.join(cmd)} failed (rc={r.returncode}): {r.stderr.strip()[:300]}")
    return r.stdout.strip()


def hardware() -> dict:
    system = platform.system()
    hw = {"system": system, "machine": platform.machine(), "cpu_count": os.cpu_count()}
    if system == "Darwin":
        mac = platform.mac_ver()[0]
        hw["os_version"] = f"macOS {mac}" if mac else ""
        hw["cpu_brand"] = _cmd_out(["sysctl", "-n", "machdep.cpu.brand_string"])
        hw["ram_bytes"] = int(_cmd_out(["sysctl", "-n", "hw.memsize"]))
    elif system == "Linux":
        try:
            pretty = platform.freedesktop_os_release().get("PRETTY_NAME", "")
        except OSError:
            pretty = ""
        hw["os_version"] = f"{pretty} (kernel {platform.release()})" if pretty else f"Linux {platform.release()}"
        cpuinfo = Path("/proc/cpuinfo").read_text()
        m = re.search(r"^model name\s*:\s*(.+)$", cpuinfo, re.M)
        hw["cpu_brand"] = m.group(1).strip() if m else ""
        m = re.search(r"^MemTotal:\s*(\d+)\s*kB", Path("/proc/meminfo").read_text(), re.M)
        hw["ram_bytes"] = int(m.group(1)) * 1024 if m else 0
    else:
        raise ReportError(f"no hardware probe for {system}; refusing to write a report without the hardware it ran on")
    missing = [k for k, v in hw.items() if not v]
    if missing:
        raise ReportError(f"hardware fields empty: {', '.join(missing)}; refusing to report unattributed numbers")
    hw["ram_gib"] = round(hw["ram_bytes"] / 2**30, 1)
    return hw


def run_export(run_dir: Path, snapshot: str, tokenizer: Path, export_dir: Path, quants: list[str],
               q4_min_cosine: float | None, log_dir: Path) -> None:
    nice = shutil.which("nice")
    if nice is None:
        raise ReportError("`nice` not found; refusing to run the export at full priority next to a training run")
    cmd = [nice, "-n", str(EXPORT_NICE), sys.executable, "-m", "export.export_model", "--run", str(run_dir),
           "--snapshot", snapshot, "--tokenizer", str(tokenizer), "--out", str(export_dir), "--quant", ",".join(quants)]
    if q4_min_cosine is not None:
        cmd += ["--q4-min-cosine", repr(q4_min_cosine)]
    log(f"export: {shlex.join(cmd[3:])}")
    out_log, err_log = log_dir / "export_stdout.log", log_dir / "export_stderr.log"
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    with open(out_log, "w") as fo, open(err_log, "w") as fe:
        # Own session, so a timeout can stop the export *and* the runtime processes it started (only ours).
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=fo, stderr=fe, stdin=subprocess.DEVNULL, env=env,
                             start_new_session=True)
        try:
            rc = p.wait(timeout=EXPORT_TIMEOUT_S)
        except BaseException:
            try:
                os.killpg(p.pid, signal.SIGKILL)  # p.pid leads the session we just created
            except ProcessLookupError:
                pass
            p.wait()
            if not isinstance(sys.exc_info()[1], subprocess.TimeoutExpired):
                raise
            rc = None
    err_text = err_log.read_text(errors="replace")
    tail = "\n".join(err_text.splitlines()[-25:])
    if err_text.startswith("nice:"):  # nice warns and runs anyway when it can't lower the priority
        log(f"WARNING: export ran at normal priority ({err_text.splitlines()[0]})")
    if rc is None:
        raise ExportFailed(124, f"export timed out after {EXPORT_TIMEOUT_S}s\n{tail}")
    for line in out_log.read_text(errors="replace").splitlines():
        log(f"  export | {line}")
    if rc != 0:
        raise ExportFailed(rc if rc > 0 else 128 - rc, tail)
    if not (export_dir / "MANIFEST.json").is_file():
        raise ExportFailed(1, f"export exited 0 but {export_dir}/MANIFEST.json is missing\n{tail}")


def parse_parity(manifest: dict, quants: list[str]) -> dict:
    par = manifest.get("parity")
    if not isinstance(par, dict):
        raise ReportError("export MANIFEST.json has no parity block; refusing to report accuracy")
    out = {}
    for q in quants:
        p = par.get(q)
        if not isinstance(p, dict):
            raise ReportError(f"export MANIFEST.json has no parity numbers for {q}")
        bad = [k for k in PARITY_KEYS if not finite_number(p.get(k))]
        if bad:
            raise ReportError(f"export parity for {q} is missing or non-finite: {', '.join(bad)}")
        out[q] = dict(p)
    return out


class _RssTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise _RssTimeout()


def measure_rss(xlm: Path, vocab_size: int, threads: int) -> dict:
    cases = (("short", "1", 1), ("ctx1000", prompt_ids(vocab_size, RSS_CTX_LEN), RSS_CTX_STEPS))
    out = {}
    for case, ids, steps in cases:
        # peak_kib's subprocess.run has no timeout; an alarm makes subprocess.run kill its child and re-raise.
        old = signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(RUNTIME_TIMEOUT_S)
        try:
            kib = peak_kib([str(XLM), str(xlm), "--ids", ids, "--steps", str(steps), "--threads", str(threads)])
        except SystemExit as e:  # rss_check fails closed with SystemExit(message)
            raise ReportError(f"peak RSS ({xlm.name}, {case}): {e.code}") from None
        except _RssTimeout:
            raise ReportError(f"peak RSS ({xlm.name}, {case}) timed out after {RUNTIME_TIMEOUT_S}s") from None
        finally:
            signal.alarm(0)
            signal.signal(signal.SIGALRM, old)
        if kib <= 0:
            raise ReportError(f"peak RSS ({xlm.name}, {case}) is {kib} KiB; refusing to report it")
        out[case] = {"peak_rss_kib": kib, "peak_rss_mib": round(kib / 1024, 2),
                     "prompt_tokens": 1 if case == "short" else RSS_CTX_LEN, "steps": steps}
    return out


def bench_once(xlm: Path, ids: str, threads: int) -> dict:
    cmd = [str(XLM), str(xlm), "--ids", ids, "--steps", str(BENCH_STEPS), "--threads", str(threads), "--bench"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=RUNTIME_TIMEOUT_S, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise ReportError(f"bench run on {xlm.name} timed out after {RUNTIME_TIMEOUT_S}s") from None
    if r.returncode != 0:
        raise ReportError(f"bench run failed (rc={r.returncode}) on {xlm.name}: {r.stderr.strip()[-300:]}")
    return parse_bench(r.stderr, r.stdout, threads, xlm.name)


def parse_bench(stderr: str, stdout: str, threads: int, name: str) -> dict:
    lines = [l for l in stderr.splitlines() if l.startswith("BENCH ")]
    if len(lines) != 1:
        raise ReportError(f"expected one BENCH line from the runtime on {name}, got {len(lines)}")
    fields = dict(kv.split("=", 1) for kv in lines[0][6:].split() if "=" in kv)
    try:
        vals = {k: float(fields[k]) for k in BENCH_KEYS}
    except (KeyError, ValueError) as e:
        raise ReportError(f"BENCH line on {name} is missing or has a bad {e}: {lines[0]}") from None
    ids_lines = [l for l in stdout.splitlines() if l.startswith("ids: ")]
    n_gen = len([x for x in ids_lines[0][5:].split(",") if x.strip()]) if len(ids_lines) == 1 else -1
    if n_gen != BENCH_STEPS:
        raise ReportError(f"bench on {name} generated {n_gen} tokens, expected {BENCH_STEPS}")
    if not all(math.isfinite(v) for v in vals.values()) or vals["avg_tok_s"] <= 0 or vals["prefill_ms"] <= 0:
        raise ReportError(f"bench on {name} returned a non-positive or non-finite number: {lines[0]}")
    if int(vals["threads"]) != threads:
        raise ReportError(f"bench on {name} ran with {int(vals['threads'])} threads, asked for {threads}")
    return vals


def summarize(xs: list[float]) -> dict:
    return {"median": statistics.median(xs), "min": min(xs), "max": max(xs), "runs": xs}


def measure_speed(xlm: Path, vocab_size: int, threads: int) -> dict:
    ids = prompt_ids(vocab_size, BENCH_PROMPT_LEN)
    runs = [bench_once(xlm, ids, threads) for _ in range(BENCH_RUNS)]
    return {
        "prompt_tokens": BENCH_PROMPT_LEN, "steps": BENCH_STEPS, "threads": threads, "n_runs": BENCH_RUNS,
        # avg_tok_s: the runtime's mean over decode steps 2..64 (step 1 is part of prefill).
        "decode_tok_s": summarize([r["avg_tok_s"] for r in runs]),
        # Time from the first prompt token to the first generated token for the 64-token prompt
        # (the runtime's prefill_ms; excludes model load). See DECISIONS.md P1 for why not prompt_tok0_ms.
        "first_token_latency_ms": summarize([r["prefill_ms"] for r in runs]),
        # The runtime's own prompt_tok0_ms: one forward pass of prompt position 0 only.
        "runtime_prompt_tok0_ms": summarize([r["prompt_tok0_ms"] for r in runs]),
        "load_init_ms": summarize([r["init_ms"] for r in runs]),
    }


def write_atomic(path: Path, text: str) -> None:
    tmp = path.parent / (path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def gate_line(q: str, thr: dict) -> str:
    """What export_model actually enforced for this format (it refuses the export when a gate fails)."""
    if q == "f32":
        return f"f32: passed export's gate (max abs diff <= {thr.get('f32_max_abs')}, top-1 agreement 1.0, greedy and chat match MLX)"
    if q == "q8":
        return f"q8: passed export's gate (min cosine >= {thr.get('q8_min_cosine')})"
    bar = thr.get("q4_min_cosine")
    if not (isinstance(bar, (int, float)) and bar > 0):
        return (f"q4: **no acceptance bar applied** (--q4-min-cosine {bar}); these q4 numbers are a reading, "
                "not an acceptance")
    return f"q4: passed export's gate (min cosine >= {bar})"


def render_md(rep: dict) -> str:
    hw, s = rep["hardware"], rep["snapshot"]
    load = rep["load_avg_1m"]
    lines = [
        f"# Post-training report: {s['name']}",
        "",
        f"Hardware: {hw['cpu_brand']}, {hw['cpu_count']} cores, {hw['ram_gib']} GiB RAM, {hw['os_version']} "
        f"({hw['system']} {hw['machine']}). Snapshot: `{s['run_dir']}` / `{s['name']}` "
        f"(SHA-256 `{s['sha256']}`, {s['sha256_source']}). Threads: {rep['threads']}. "
        f"Measured {rep['started_at']}; 1-min load average {load['at_start']:.2f} at start, "
        f"{load['before_measure']:.2f} after export, {load['after_measure']:.2f} at end.",
        "",
    ]
    if load["at_start"] >= BUSY_LOAD:
        lines += [f"> **Machine was busy at start (1-min load {load['at_start']:.2f} >= {BUSY_LOAD}).** Other work was "
                  "using the CPU, so decode and first-token speeds may be lower than on an idle machine. Don't use "
                  "these speed numbers as release numbers.", ""]
    lines += [
        "| Format | Size (MiB) | Peak RSS short (MiB) | Peak RSS ctx1000 (MiB) | Decode tok/s "
        f"| First-token ms ({BENCH_PROMPT_LEN}-tok prompt) | Top-1 agreement vs fp32 | Min cosine vs fp32 "
        "| Max abs logit diff | Greedy / chat = MLX |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    yn = {True: "yes", False: "**no**"}
    for q, f in rep["formats"].items():
        sp, p = f["speed"], f["parity"]
        tps, ftl = sp["decode_tok_s"], sp["first_token_latency_ms"]
        flags = f"{yn.get(p.get('greedy_matches_mlx'), 'n/a')} / {yn.get(p.get('chat_matches_mlx'), 'n/a')}"
        lines.append(
            f"| {q} | {f['size_bytes'] / 2**20:.2f} | {f['rss']['short']['peak_rss_mib']:.2f} "
            f"| {f['rss']['ctx1000']['peak_rss_mib']:.2f} "
            f"| {tps['median']:.2f} ({tps['min']:.2f}–{tps['max']:.2f}) "
            f"| {ftl['median']:.1f} ({ftl['min']:.1f}–{ftl['max']:.1f}) "
            f"| {p['top1_agreement']:.4f} | {p['min_cosine']:.6f} | {p['max_abs_logit_diff']:.2e} | {flags} |")
    thr = rep.get("export_thresholds") or {}
    lines += ["", "Gates:"] + [f"- {gate_line(q, thr)}" for q in rep["formats"]]
    any_p = next(iter(rep["formats"].values()))["parity"]
    lines += [
        "",
        f"Decode tok/s and first-token ms: median (min–max) of {BENCH_RUNS} runs, {BENCH_PROMPT_LEN}-token prompt, "
        f"{BENCH_STEPS} steps (decode at positions {BENCH_PROMPT_LEN}–{BENCH_PROMPT_LEN + BENCH_STEPS - 1}, so short "
        "context), warm page cache. First-token ms is the time from the first prompt token to the first generated "
        f"token (prefill of the {BENCH_PROMPT_LEN}-token prompt); it excludes process start and model load. Peak RSS: "
        f"`/usr/bin/time`, 1-token run and {RSS_CTX_LEN}-token context. Top-1 agreement, min cosine, max abs logit "
        f"diff, and greedy/chat match are export_model's parity numbers against MLX fp32 over "
        f"{any_p.get('positions', '?')} probe positions (longest probe {any_p.get('longest_probe', '?')} tokens). "
        "They measure fidelity to fp32, not task accuracy on an eval set.",
        "",
    ]
    return "\n".join(lines)


def build(a: argparse.Namespace, argv: list[str]) -> dict:
    if a.threads < 1:
        raise ReportError("--threads must be >= 1")
    quants = parse_quants(a.quant, a.q4_min_cosine)
    out = Path(a.out).absolute()
    if out.exists() or out.is_symlink():
        raise ReportError(f"{out} already exists; choose a new --out")
    run_dir = Path(a.run).absolute()
    ro, rr = out.resolve(), run_dir.resolve()
    if ro == rr or rr in ro.parents:
        raise ReportError(f"--out {out} is inside --run {run_dir}; the run dir is read-only to this tool")
    tokenizer = Path(a.tokenizer).absolute()
    snap_name, snap_path, snap_sha, sha_source = resolve_snapshot(run_dir, a.snapshot)
    if not XLM.is_file():
        raise ReportError(f"{XLM} not built; run make in runtime/")
    hw = hardware()
    started = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    load_start = os.getloadavg()[0]

    out.mkdir(parents=True)
    a.created_out = True
    export_dir = out / "export"
    t0 = time.monotonic()
    # The resolved name, not "best": best.json can't move between our read and the export's.
    run_export(run_dir, snap_name, tokenizer, export_dir, quants, a.q4_min_cosine, out)
    export_s = time.monotonic() - t0
    manifest = json.loads((export_dir / "MANIFEST.json").read_text())
    if manifest.get("source_snapshot_sha256") != snap_sha:
        raise ReportError(f"export hashed the snapshot as {manifest.get('source_snapshot_sha256')}, "
                          f"but its {sha_source} SHA-256 is {snap_sha}; refusing to attribute the numbers")
    parity = parse_parity(manifest, quants)
    vocab_size = manifest.get("model_config", {}).get("vocab_size")
    if not isinstance(vocab_size, int) or vocab_size < 2:
        raise ReportError(f"export MANIFEST.json has no usable model_config.vocab_size ({vocab_size!r})")
    log(f"export done in {export_s:.0f}s")

    t1 = time.monotonic()
    load_before = os.getloadavg()[0]
    formats = {}
    for q in quants:
        xlm = export_dir / f"model_{q}.xlm"
        if not xlm.is_file():
            raise ReportError(f"export reported success but {xlm} is missing")
        file_sha = manifest.get("files_sha256", {}).get(xlm.name)
        if not isinstance(file_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", file_sha):
            raise ReportError(f"export MANIFEST.json has no SHA-256 for {xlm.name}")
        rss = measure_rss(xlm, vocab_size, a.threads)
        log(f"{q}: peak RSS short {rss['short']['peak_rss_mib']} MiB, ctx1000 {rss['ctx1000']['peak_rss_mib']} MiB")
        speed = measure_speed(xlm, vocab_size, a.threads)
        log(f"{q}: decode {speed['decode_tok_s']['median']:.2f} tok/s, "
            f"first token {speed['first_token_latency_ms']['median']:.1f} ms (median of {BENCH_RUNS})")
        formats[q] = {"file": str(xlm), "size_bytes": xlm.stat().st_size,
                      "sha256": file_sha, "rss": rss, "speed": speed,
                      "parity": parity[q]}
    load_after = os.getloadavg()[0]

    rep = {
        "contract": "P1",
        "command": shlex.join([sys.executable, "-m", "release.post_train_report", *argv]),
        "started_at": started,
        "finished_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "seconds": {"export": round(export_s, 1), "measure": round(time.monotonic() - t1, 1)},
        "snapshot": {"run_dir": str(run_dir), "requested": a.snapshot, "name": snap_name, "file": str(snap_path),
                     "sha256": snap_sha, "sha256_source": sha_source},
        "tokenizer": str(tokenizer),
        "export_dir": str(export_dir),
        "export_thresholds": manifest.get("thresholds"),
        "threads": a.threads,
        "load_avg_1m": {"at_start": load_start, "before_measure": load_before, "after_measure": load_after},
        "hardware": hw,
        "formats": formats,
    }
    write_atomic(out / "post_train_report.json", json.dumps(rep, indent=2) + "\n")
    write_atomic(out / "post_train_report.md", render_md(rep))
    return rep


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(prog="python -m release.post_train_report", description=__doc__.split("\n")[0])
    ap.add_argument("--run", required=True, help="training run dir (read only)")
    ap.add_argument("--snapshot", required=True, help="step_N or best (resolved via snapshots/best.json)")
    ap.add_argument("--tokenizer", required=True)
    ap.add_argument("--out", required=True, help="new output dir; refused if it exists")
    ap.add_argument("--quant", default="f32,q8", help="formats to export (default f32,q8); q4 needs --q4-min-cosine")
    ap.add_argument("--q4-min-cosine", type=float, help="adds q4 to the export with this acceptance bar")
    ap.add_argument("--threads", type=int, default=4, help="runtime threads for the RSS and speed runs")
    a = ap.parse_args(argv)
    try:
        rep = build(a, argv)
    except ExportFailed as e:
        print(f"post_train_report: export failed (exit {e.rc}); stopping, nothing measured. "
              f"Logs and any partial export are under {Path(a.out).absolute()}.\n--- export stderr tail ---\n{e.tail}",
              file=sys.stderr)
        return e.rc
    except ReportError as e:
        left = (f" Partial output (no report) left at {Path(a.out).absolute()}."
                if getattr(a, "created_out", False) else "")
        print(f"post_train_report: {e}{left}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as e:  # JSONDecodeError is a ValueError
        print(f"post_train_report: unexpected {type(e).__name__}: {e}; stopping, no report written", file=sys.stderr)
        return 3
    out = Path(a.out).absolute()
    log(f"wrote {out / 'post_train_report.json'} and {out / 'post_train_report.md'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
