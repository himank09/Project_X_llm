# Contract W1: Weight file format and C inference runtime (chunk C7)

- **Owner:** Antigravity
- **Folder:** `runtime/` (the only folder this chunk may write to)
- **Status:** written 2026-12-20 under Himank's instruction to continue Antigravity work
- **Read-only references:** `bench/bench_mlx.py` (the architecture to match), `tokenizer/bpe.py` (the tokenizer), and `.venv/bin/python` (numpy and mlx available).
- **Off limits:** writing anywhere outside `runtime/`, installing packages, and downloads. Shared docs (`PROJECT_NOTES.md`, `CHANGELOG.md`, `FILE_INDEX.md`) are edited only by Claude Code; report changes in `runtime/REPORT.md` instead.

## Why this exists

The trained model must run on any 16 GB CPU machine (Intel, AMD, or ARM) with no Python or PyTorch. No trained weights exist yet, so this chunk builds and proves the runtime on **randomly initialized** weights of the exact final architecture. When training finishes, an exporter writes real weights in this same format.

## Architecture (fixed by D6; must match `bench/bench_mlx.py` exactly)

| Field | Value |
|---|---|
| Hidden size `dim` | 768 |
| Layers `n_layers` | 12 |
| Heads `n_heads` | 12 (head dim 64) |
| SwiGLU hidden size `ffn_dim` | 2048 |
| Vocabulary `vocab_size` | 32768 (read from the file, never hard-coded) |
| Context `max_seq` | 1024 |
| RMSNorm epsilon | 1e-5, with a learned weight and no bias |
| RoPE | base 10000, **half-split (non-interleaved)** layout, which is MLX `nn.RoPE(traditional=False)`, applied to q and k |
| Attention | causal, scale `1/sqrt(64)`, no biases anywhere |
| Block | `x = x + Wo · attn(RMSNorm1(x))`, then `x = x + W2 · (silu(W1 · h) * (W3 · h))` with `h = RMSNorm2(x)` |
| Output | final RMSNorm, then logits = `tok_emb · x` (tied embeddings) |
| `Wqkv` | one fused `[3·dim, dim]` matrix with q rows, then k rows, then v rows |

All matrices use the `[out, in]` layout and compute `y = W x`, matching MLX and PyTorch `Linear.weight`.

## File format `.xlm` (little-endian, version 1)

**Header: exactly 256 bytes, zero-padded.**

| Offset | Type | Field |
|---|---|---|
| 0 | 4 bytes | magic `XLM1` |
| 4 | u32 | version = 1 |
| 8 | u32 | weight type: 0 = f32, 1 = int8 (`q8`) |
| 12 | u32 ×7 | `dim`, `n_layers`, `n_heads`, `ffn_dim`, `vocab_size`, `max_seq`, `group_size` (0 for f32) |
| 40 | f32 ×2 | `norm_eps`, `rope_base` |

**Tensor order** after the header:
1. `tok_emb` `[V, dim]`
2. For each layer: `attn_norm [dim]`, `wqkv [3·dim, dim]`, `wo [dim, dim]`, `mlp_norm [dim]`, `w1 [ffn, dim]`, `w3 [ffn, dim]`, `w2 [dim, ffn]`
3. `final_norm [dim]`

**Storage rules:**
- Norm weights are always f32.
- **In q8 files**, each 2-D matrix is stored as int8 groups of `group_size` values along the `in` dimension. Each group carries one f32 scale (symmetric, with `scale = max|w| / 127`). All the scales for a matrix come first, then all its int8 values. `tok_emb` is quantized the same way.
- Start each tensor on a 64-byte boundary, so the file can be `mmap`ed.

## Deliverables in `runtime/`

1. **`ref_forward.py`:** a numpy fp32 forward pass written from this contract alone, with `forward(weights, ids) -> logits[T, V]`.
2. **`export.py`:** writes a `.xlm` file from a dict of numpy arrays. Supports f32 and q8 (group size 64 by default). It also writes `make_random(seed)`, which builds random weights for the architecture above (std 0.02, norms set to 1.0).
3. **`xlm.c` (plus a `Makefile`):** a C11 runtime.
   - Uses only libc and libm. Builds with `cc -O3 -std=c11 -Wall -Wextra -Werror` on macOS and Linux, with no platform-specific intrinsics unless they have a portable fallback.
   - Loads the weights with `mmap`.
   - Runs the forward pass with a **KV cache**.
   - Supports f32 and q8 matrix-vector multiply.
   - Sampler: greedy, temperature, and top-p, with a fixed `--seed`.
   - **Decodes** IDs to text from a vocabulary byte table, written by `export.py` as a sidecar file `.vocab` built from `tokenizer/bpe.py`.
   - Optionally uses multiple threads (pthreads), as long as a single-threaded build also works.
   - **Command line:**
     - `./xlm model.xlm --ids 1,2,3 --steps N [--temp T --top-p P --seed S]` prints the generated IDs and the decoded text.
     - `--dump-logits path` writes the fp32 logits at every position, for the parity tests.
   - Text encoding in C is **out of scope** for v1. Inputs are token IDs, and a later contract covers the C encoder.

## Tests (`runtime/test_runtime.py`, `unittest`, all within 75 s)

1. **numpy vs. MLX:** `ref_forward.py` matches the MLX `GPT` model from `bench/bench_mlx.py`, using identical random weights, fp32, on the MLX CPU device. Max absolute logit difference ≤ 1e-4.
2. **C vs. numpy, f32:** `xlm` matches `ref_forward.py` for every position of 3 prompts (lengths 1, 17, and 200). Max absolute difference ≤ 1e-4.
3. **KV cache:** incremental generation with the cache gives the same logits as a full recompute at each step. Max absolute difference ≤ 1e-4.
4. **q8 vs. f32:** report the max absolute difference, the cosine similarity of the logits (must be ≥ 0.999), and the top-1 agreement rate. Report them; only the cosine has a threshold.
5. **Determinism:** the same seed and settings give identical output across 2 runs. Greedy decoding equals the argmax of the numpy logits.
6. **Malformed files:** a truncated file, bad magic, or mismatched sizes make the program exit non-zero with a clear message, never crash or read out of bounds. Run it once under `-fsanitize=address,undefined`.

## Report back (`runtime/REPORT.md`)

Measured on this Mac (not estimated), for the full-size random model in f32 and q8:
- file size;
- peak RSS memory;
- load time;
- tokens per second for single-threaded and multi-threaded decoding at context positions 1, 256, and 1000, with the worst case;
- the full test output pasted verbatim;
- everything left unfinished, and every shortcut taken.

## Done means

The format and command line match this contract exactly, all 6 tests pass, the build is warning-free with `-Werror`, the ASan/UBSan run is clean, and nothing outside `runtime/` changed.
