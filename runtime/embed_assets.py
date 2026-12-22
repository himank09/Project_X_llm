"""Generate runtime/web_assets.h from runtime/web/ static assets (Contract W8, D50/D51).

Verifies runtime/web/vendor/MERMAID.sha256 before embedding.
Emits compact chunked C string literals (<= 4,000 raw bytes per chunk) so every
literal stays below ISO C11 (4,095) and MSVC/clang-cl C2026 (16,380) limits while
keeping runtime/web_assets.h near 1:1 with the raw asset bytes.

Usage:
    .venv/bin/python runtime/embed_assets.py
    .venv/bin/python runtime/embed_assets.py --check
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys

RUNTIME_DIR = Path(__file__).resolve().parent
WEB_DIR = RUNTIME_DIR / "web"
OUT_PATH = RUNTIME_DIR / "web_assets.h"
MERMAID_SHA_PATH = WEB_DIR / "vendor" / "MERMAID.sha256"

# Keep each C string literal chunk strictly <= 4,000 raw bytes (below ISO C11 4,095
# and MSVC C2026 16,380 concatenated-literal limits).
CHUNK_RAW_BYTES = 4000
LINE_MAX_CHARS = 120

# (url_path, content_type, is_sandbox_frame, symbol_prefix, file_path)
ASSETS: tuple[tuple[str, str, bool, str, Path], ...] = (
    ("/", "text/html; charset=utf-8", False, "WEB_ASSET_INDEX_HTML", WEB_DIR / "index.html"),
    ("/app.js", "application/javascript; charset=utf-8", False, "WEB_ASSET_APP_JS", WEB_DIR / "app.js"),
    ("/app.css", "text/css; charset=utf-8", False, "WEB_ASSET_APP_CSS", WEB_DIR / "app.css"),
    (
        "/mermaid-frame.html",
        "text/html; charset=utf-8",
        True,
        "WEB_ASSET_MERMAID_FRAME_HTML",
        WEB_DIR / "mermaid_frame.html",
    ),
    (
        "/mermaid-frame.js",
        "application/javascript; charset=utf-8",
        False,
        "WEB_ASSET_MERMAID_FRAME_JS",
        WEB_DIR / "mermaid_frame.js",
    ),
    (
        "/vendor/mermaid.min.js",
        "application/javascript; charset=utf-8",
        False,
        "WEB_ASSET_MERMAID_JS",
        WEB_DIR / "vendor" / "mermaid.min.js",
    ),
)


def _verify_mermaid_pin() -> None:
    if not MERMAID_SHA_PATH.is_file():
        raise RuntimeError(f"Missing pinned checksum file: {MERMAID_SHA_PATH}")
    checked = 0
    for raw_line in MERMAID_SHA_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2:
            raise RuntimeError(f"Malformed line in {MERMAID_SHA_PATH}: {raw_line!r}")
        expected_hex, rel_name = parts
        target = WEB_DIR / "vendor" / rel_name
        if not target.is_file():
            raise RuntimeError(f"Missing pinned vendor file: {target}")
        actual_hex = hashlib.sha256(target.read_bytes()).hexdigest()
        if actual_hex != expected_hex.lower():
            raise RuntimeError(
                f"SHA-256 mismatch for {target}: expected {expected_hex}, got {actual_hex}"
            )
        checked += 1
    if checked < 2:
        raise RuntimeError(
            f"Expected at least mermaid.min.js and MERMAID_LICENSE in {MERMAID_SHA_PATH}"
        )


def _escape_c_chunk(chunk: bytes) -> str:
    """Encode bytes into wrapped adjacent C string literals, trigraph- and octal-safe."""
    lines: list[str] = []
    cur: list[str] = []
    cur_len = 0
    prev_was_qmark = False

    for b in chunk:
        if b == 0x22:  # '"'
            tok = '\\"'
            prev_was_qmark = False
        elif b == 0x5C:  # '\\'
            tok = "\\\\"
            prev_was_qmark = False
        elif b == 0x0A:  # '\n'
            tok = "\\n"
            prev_was_qmark = False
        elif b == 0x0D:  # '\r'
            tok = "\\r"
            prev_was_qmark = False
        elif b == 0x09:  # '\t'
            tok = "\\t"
            prev_was_qmark = False
        elif b == 0x3F:  # '?'
            # Break C11 trigraph sequences ('??=') by escaping consecutive '?'
            tok = "\\?" if prev_was_qmark else "?"
            prev_was_qmark = True
        elif 0x20 <= b <= 0x7E:
            tok = chr(b)
            prev_was_qmark = False
        else:
            # Always 3-digit octal so following ASCII digits never merge into the escape
            tok = f"\\{b:03o}"
            prev_was_qmark = False

        if cur_len + len(tok) > LINE_MAX_CHARS and cur:
            lines.append('"' + "".join(cur) + '"')
            cur = [tok]
            cur_len = len(tok)
        else:
            cur.append(tok)
            cur_len += len(tok)

    if cur or not lines:
        lines.append('"' + "".join(cur) + '"')
    return "\n".join(lines)


def _format_asset_chunks(symbol: str, data: bytes) -> tuple[str, int]:
    chunks = [data[i : i + CHUNK_RAW_BYTES] for i in range(0, len(data), CHUNK_RAW_BYTES)]
    lines: list[str] = [f"static const WebAssetChunk {symbol}_CHUNKS[{len(chunks)}] = {{"]
    for ch in chunks:
        lit = _escape_c_chunk(ch)
        lines.append(f"{{{lit},{len(ch)}U}},")
    lines.append("};")
    return "\n".join(lines), len(chunks)


def render_header() -> str:
    _verify_mermaid_pin()
    parts: list[str] = [
        "/* AUTO-GENERATED by runtime/embed_assets.py — DO NOT EDIT BY HAND. */",
        "#ifndef XLM_WEB_ASSETS_H",
        "#define XLM_WEB_ASSETS_H",
        "",
        "#include <stdbool.h>",
        "#include <stddef.h>",
        "",
        "typedef struct {",
        "    const char *data;",
        "    size_t len;",
        "} WebAssetChunk;",
        "",
        "typedef struct {",
        "    const char *path;",
        "    const char *content_type;",
        "    bool is_sandbox_frame;",
        "    const WebAssetChunk *chunks;",
        "    size_t n_chunks;",
        "    size_t len;",
        "    const char *sha256_hex;",
        "} WebAsset;",
        "",
    ]

    entries: list[str] = []
    for url_path, content_type, is_frame, symbol, file_path in ASSETS:
        if not file_path.is_file():
            raise RuntimeError(f"Missing web asset: {file_path}")
        raw = file_path.read_bytes()
        if len(raw) == 0:
            raise RuntimeError(f"Empty web asset: {file_path}")
        digest = hashlib.sha256(raw).hexdigest()
        chunk_src, n_chunks = _format_asset_chunks(symbol, raw)
        parts.append(f"/* {url_path} ({len(raw)} bytes, {n_chunks} chunks, sha256={digest}) */")
        parts.append(chunk_src)
        parts.append("")
        entries.append(
            f'    {{"{url_path}", "{content_type}", {"true" if is_frame else "false"}, '
            f'{symbol}_CHUNKS, {n_chunks}U, {len(raw)}U, "{digest}"}},'
        )

    parts.append(f"#define WEB_ASSET_COUNT {len(ASSETS)}U")
    parts.append("")
    parts.append("static const WebAsset WEB_ASSETS[WEB_ASSET_COUNT] = {")
    parts.extend(entries)
    parts.append("};")
    parts.append("")
    parts.append("#endif /* XLM_WEB_ASSETS_H */")
    parts.append("")
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description="Embed runtime/web assets into runtime/web_assets.h")
    ap.add_argument(
        "--check",
        action="store_true",
        help="Verify committed runtime/web_assets.h matches generated bytes (exit non-zero on diff)",
    )
    args = ap.parse_args()

    rendered = render_header().encode("utf-8")
    if args.check:
        if not OUT_PATH.is_file():
            sys.stderr.write(f"error: {OUT_PATH} does not exist\n")
            return 1
        existing = OUT_PATH.read_bytes()
        if existing != rendered:
            sys.stderr.write(
                f"error: {OUT_PATH} is out of date; run .venv/bin/python runtime/embed_assets.py\n"
            )
            return 1
        return 0

    OUT_PATH.write_bytes(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
