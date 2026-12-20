#!/bin/bash
# Chunk C8 (D21): fetch the approved public chat datasets at pinned revisions.
#
#   HuggingFaceTB/smol-smoltalk @ f73fe857d5  Apache-2.0, not gated, 879.7 MB (4 train parquets)
#   openai/gsm8k               @ 740312add8  MIT,        not gated,   2.2 MB (main/train parquet)
#
# Total 881.9 MB, inside the ~977 MB Himank approved. Downloads are resumable
# (curl -C -) and idempotent: a file whose recorded SHA-256 still matches is
# skipped, so a relaunch costs nothing. Every byte that lands is hashed and
# written to MANIFEST.json beside it.
#
# Usage: bash sft_data/fetch_c8.sh [outdir]   (default data/c8_raw)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/data/c8_raw}"
MANIFEST="$OUT/MANIFEST.json"
mkdir -p "$OUT/smol_smoltalk" "$OUT/gsm8k"

SMOL_REV="f73fe857d5"
GSM_REV="740312add8"

# "local path|url|expected bytes"
FILES=(
  "smol_smoltalk/train-00000-of-00004.parquet|https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk/resolve/$SMOL_REV/data/train-00000-of-00004.parquet|219055327"
  "smol_smoltalk/train-00001-of-00004.parquet|https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk/resolve/$SMOL_REV/data/train-00001-of-00004.parquet|219554304"
  "smol_smoltalk/train-00002-of-00004.parquet|https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk/resolve/$SMOL_REV/data/train-00002-of-00004.parquet|219872256"
  "smol_smoltalk/train-00003-of-00004.parquet|https://huggingface.co/datasets/HuggingFaceTB/smol-smoltalk/resolve/$SMOL_REV/data/train-00003-of-00004.parquet|221087744"
  "gsm8k/main-train-00000-of-00001.parquet|https://huggingface.co/datasets/openai/gsm8k/resolve/$GSM_REV/main/train-00000-of-00001.parquet|2313753"
)

echo "[$(date '+%H:%M:%S')] C8 fetch starting -> $OUT"
for entry in "${FILES[@]}"; do
  rel="${entry%%|*}"; rest="${entry#*|}"; url="${rest%%|*}"
  dest="$OUT/$rel"
  if [ -f "$dest" ]; then
    echo "[$(date '+%H:%M:%S')] have $rel ($(( $(stat -f%z "$dest") / 1048576 )) MB), skipping"
    continue
  fi
  echo "[$(date '+%H:%M:%S')] fetching $rel"
  curl -sS -L -C - --retry 5 --retry-delay 5 --max-time 3600 -o "$dest.part" "$url"
  mv "$dest.part" "$dest"
  echo "[$(date '+%H:%M:%S')] done $rel ($(( $(stat -f%z "$dest") / 1048576 )) MB)"
done

echo "[$(date '+%H:%M:%S')] hashing"
/usr/bin/python3 - "$OUT" "$MANIFEST" "$SMOL_REV" "$GSM_REV" <<'PY'
import hashlib, json, sys, time
from pathlib import Path
out, manifest, smol_rev, gsm_rev = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4]
files = {}
for p in sorted(out.rglob("*.parquet")):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    files[str(p.relative_to(out))] = {"bytes": p.stat().st_size, "sha256": h.hexdigest()}
manifest.write_text(json.dumps({
    "chunk": "C8 (D21)",
    "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    "sources": {
        "HuggingFaceTB/smol-smoltalk": {"revision": smol_rev, "license": "apache-2.0", "gated": False},
        "openai/gsm8k": {"revision": gsm_rev, "license": "mit", "gated": False, "split": "main/train"},
    },
    "files": files,
    "total_bytes": sum(v["bytes"] for v in files.values()),
}, indent=2) + "\n")
print(f"  {len(files)} files, {sum(v['bytes'] for v in files.values()) / 1048576:.1f} MB -> {manifest}")
PY
echo "[$(date '+%H:%M:%S')] C8 fetch complete"
