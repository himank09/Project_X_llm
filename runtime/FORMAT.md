# `.xlm` and `.vocab` Binary File Formats (`runtime/`)

All multi-byte integers and IEEE-754 `float32` values are stored in **little-endian** byte order. Both formats are validated fail-closed before dynamic memory allocation or execution.

---

## 1. `.xlm` Model Weight File (Version 1)

### 1.1 Header Layout (256 bytes, offsets `0..255`)

| Byte Offset | Size (B) | Type | Field | Constraints |
|---:|---:|---|---|---|
| `0..3` | 4 | `char[4]` | `magic` | Exact ASCII `"XLM1"` (`58 4C 4D 31`) |
| `4..7` | 4 | `u32` | `version` | `1` |
| `8..11` | 4 | `u32` | `weight_type` | `0` = `f32`, `1` = `q8` (symmetric per-group `int8`), `2` = `q4` (symmetric per-group `int4`) |
| `12..15` | 4 | `u32` | `dim` | `1 <= dim <= 8192`, `dim % n_heads == 0`, `(dim / n_heads) % 2 == 0` |
| `16..19` | 4 | `u32` | `n_layers` | `1 <= n_layers <= 128` |
| `20..23` | 4 | `u32` | `n_heads` | `1 <= n_heads <= 256` |
| `24..27` | 4 | `u32` | `ffn_dim` | `1 <= ffn_dim <= 65536` |
| `28..31` | 4 | `u32` | `vocab_size` | `1 <= vocab_size <= 262144` |
| `32..35` | 4 | `u32` | `max_seq` | `1 <= max_seq <= 32768` |
| `36..39` | 4 | `u32` | `group_size` | `0` when `weight_type == 0`; `1 <= group_size <= 4096` dividing both `dim` and `ffn_dim` when `weight_type == 1`; even `2 <= group_size <= 4096` dividing both `dim` and `ffn_dim` when `weight_type == 2` |
| `40..43` | 4 | `f32` | `norm_eps` | Finite IEEE-754 `float32`, `> 0.0` |
| `44..47` | 4 | `f32` | `rope_base` | Finite IEEE-754 `float32`, `> 0.0` |
| `48..79` | 32 | `u8[32]` | `vocab_sha256` | Raw 32-byte SHA-256 digest of the `.vocab` file, or all zeros (`0x00 * 32`) if unrecorded |
| `80..255` | 176 | `u8[176]` | `reserved` | Must be all zeros (`0x00 * 176`) |

### 1.2 `vocab_sha256` Verification Semantics

- `.vocab` files are **never** auto-discovered; `--vocab <path>` must be supplied explicitly on the command line.
- When `--vocab <path>` is given and `vocab_sha256` (bytes `48..79`) is **not** all zeros: the runtime computes the SHA-256 of `<path>` and refuses to start unless the 32-byte digest matches `vocab_sha256` bit-for-bit.
- When `--vocab <path>` is given and `vocab_sha256` is **all zeros** (`0x00 * 32`): no hash was recorded at export time (e.g., pre-W2 `.xlm` files or `export_xlm(..., vocab_sha256=None)`); the runtime prints one warning to `stderr` and continues.

### 1.3 Tensor Payload Layout (offset `256` to EOF)

Every tensor begins at the next **64-byte-aligned** file offset (`align_up(offset, 64)`), padded with zero bytes (`0x00`) between tensors. There is no trailing padding after the final tensor; the loader requires `file_size == expected_end_offset`.

Tensor order (all 2-D matrices use `[out, in]` row-major layout):

1. `tok_emb`: `[vocab_size, dim]` (matrix: `f32`, `q8`, or `q4`)
2. For `layer = 0 .. n_layers - 1`:
   - `layers.{layer}.attn_norm`: `[dim]` (always `f32`)
   - `layers.{layer}.wqkv`: `[3 * dim, dim]` (matrix: `f32`, `q8`, or `q4`; `q`, then `k`, then `v` rows)
   - `layers.{layer}.wo`: `[dim, dim]` (matrix: `f32`, `q8`, or `q4`)
   - `layers.{layer}.mlp_norm`: `[dim]` (always `f32`)
   - `layers.{layer}.w1`: `[ffn_dim, dim]` (matrix: `f32`, `q8`, or `q4`)
   - `layers.{layer}.w3`: `[ffn_dim, dim]` (matrix: `f32`, `q8`, or `q4`)
   - `layers.{layer}.w2`: `[dim, ffn_dim]` (matrix: `f32`, `q8`, or `q4`)
3. `final_norm`: `[dim]` (always `f32`)

Matrix encodings:
- **`f32` (`weight_type == 0`):** `rows * cols` contiguous little-endian `float32` values (`4 * rows * cols` bytes).
- **`q8` (`weight_type == 1`):** symmetric per-group quantization along `cols` (`in` dimension) with `n_groups = cols / group_size`:
  1. `scales`: `rows * n_groups` contiguous little-endian `float32` values (`scale = max(|group|) / 127.0`), starting on the tensor's 64-byte-aligned offset.
  2. `qvals`: `rows * cols` contiguous signed `int8` values (`clip(rint(w / scale), -127, 127)`, or `0` when `scale == 0`), immediately following `scales` with no internal padding.
- **`q4` (`weight_type == 2`):** symmetric per-group 4-bit quantization along `cols` (`in` dimension) with even `group_size` in `2..4096` dividing both `dim` and `ffn_dim`, and `n_groups = cols / group_size`:
  1. `scales`: `rows * n_groups` contiguous little-endian `float32` values (`scale = max(|group|) / 7.0`; a zero group gets `scale = 0.0`), starting on the tensor's 64-byte-aligned offset.
  2. `packed`: `rows * (cols / 2)` contiguous `uint8` bytes immediately following `scales` with no internal padding, packing 2 quantized weights per byte. For each weight `w`, `q = clamp(round(w / scale), -7, 7)` (or `0` when `scale == 0.0`), stored biased as `code = q + 8` in `1..15` (`0x1..0xF`). The **low nibble** (`byte & 0x0F`) holds the **even** column `2*j` and the **high nibble** (`byte >> 4`) holds the **odd** column `2*j + 1`. Code `0` (representing `-8`) never appears; loaders reject any `q4` file containing a `0` nibble in any quantized matrix.

---

## 2. `.vocab` Vocabulary & BPE Merge Sidecar (`XLV1`, Versions 1 and 2)

### 2.1 Version 2 Layout (Default in W2: Decoding + C `--text` BPE Encoding)

| Byte Offset | Size (B) | Type | Field | Constraints |
|---:|---:|---|---|---|
| `0..3` | 4 | `char[4]` | `magic` | Exact ASCII `"XLV1"` (`58 4C 56 31`) |
| `4..7` | 4 | `u32` | `version` | `2` |
| `8..11` | 4 | `u32` | `vocab_size` | Must match `.xlm` `vocab_size` (`1 <= vocab_size <= 262144`) |
| `12..15` | 4 | `u32` | `total_bytes` | Total byte pool size (`total_bytes <= 67,108,864`) |
| `16..19` | 4 | `u32` | `n_merges` | `0` if `vocab_size < 256`, else `0 <= n_merges <= vocab_size - 256` |
| `20 .. 20 + 4*(V+1) - 1` | `4 * (V + 1)` | `u32[V + 1]` | `offsets` | Monotonic (`offsets[0] == 0`, `offsets[i] <= offsets[i+1]`, `offsets[V] == total_bytes`) |
| `...` | `total_bytes` | `u8[total_bytes]` | `pool` | Concatenated raw token byte slices (`token[i] = pool[offsets[i] .. offsets[i+1]]`) |
| `...` | `8 * n_merges` | `u32[n_merges][2]` | `merges` | Ordered `(left_id, right_id)` pairs; merge `idx` produces token ID `256 + idx` with `left_id < 256 + idx`, `right_id < 256 + idx`, no duplicate pairs, and `token[256 + idx] == token[left_id] || token[right_id]` |

Exact file size: `20 + 4 * (vocab_size + 1) + total_bytes + 8 * n_merges` bytes. When `vocab_size >= 256`, IDs `0..255` map to single raw bytes `0x00..0xFF`, IDs `256 .. 256 + n_merges - 1` map to merged tokens, and IDs `256 + n_merges .. vocab_size - 1` map to special tokens (excluded when encoding ordinary `--text` prompts with `allow_special=False`).

### 2.2 Version 1 Layout (Legacy W1 Decode-Only Compatibility)

| Byte Offset | Size (B) | Type | Field |
|---:|---:|---|---|
| `0..3` | 4 | `char[4]` | `magic` (`"XLV1"`) |
| `4..7` | 4 | `u32` | `version` (`1`) |
| `8..11` | 4 | `u32` | `vocab_size` |
| `12..15` | 4 | `u32` | `total_bytes` |
| `16 .. 16 + 4*(V+1) - 1` | `4 * (V + 1)` | `u32[V + 1]` | `offsets` |
| `...` | `total_bytes` | `u8[total_bytes]` | `pool` |

Exact file size: `16 + 4 * (vocab_size + 1) + total_bytes` bytes. Accepted by `xlm` for `--ids` output decoding; `--text` requires a Version 2 `.vocab` containing BPE merges.
