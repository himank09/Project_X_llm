"""Shared Stage 0 benchmark settings. Pure Python, no framework imports.

Both framework benchmarks build the same Llama-style decoder (RMSNorm, RoPE,
SwiGLU, tied embeddings) from these configs, so their numbers are comparable.
"""

import json
import statistics

VOCAB = 32768
SEQ = 1024
BATCH = 8
WARMUP_STEPS = 5
MEASURE_STEPS = 20
LR = 1e-3
EMB_INIT_STD = 0.02

SIZES = {
    "XS": dict(d=384, L=6, H=6, ffn=1024),
    "S": dict(d=640, L=10, H=10, ffn=1728),
    "M": dict(d=768, L=12, H=12, ffn=2048),
    "L": dict(d=1024, L=16, H=16, ffn=2816),
}


def param_counts(cfg, vocab=VOCAB):
    """Return (total params, params that take part in matmuls).

    Total counts the tied embedding once. The matmul count includes the tied
    output head (vocab x d), which costs FLOPs even though the input lookup does not.
    """
    d, n_layers, ffn = cfg["d"], cfg["L"], cfg["ffn"]
    per_layer = 4 * d * d + 3 * d * ffn + 2 * d  # attention, SwiGLU MLP, two RMSNorms
    total = vocab * d + n_layers * per_layer + d  # + final norm
    matmul = n_layers * (4 * d * d + 3 * d * ffn) + vocab * d
    return total, matmul


def train_flops_per_token(cfg, seq=SEQ, vocab=VOCAB):
    """Training FLOPs per token: 6 * matmul params + 12 * L * T * d for attention.

    Attention is counted without the causal halving, the common PaLM-style convention.
    """
    _, matmul = param_counts(cfg, vocab)
    return 6 * matmul + 12 * cfg["L"] * seq * cfg["d"]


def summarize(step_times, cfg, extra):
    """Build the single JSON result line from measured per-step times."""
    ordered = sorted(step_times)
    median = statistics.median(ordered)
    p90 = ordered[min(len(ordered) - 1, int(round(0.9 * (len(ordered) - 1))))]
    tokens_per_step = BATCH * SEQ
    tokens_per_s = tokens_per_step / median
    total, matmul = param_counts(cfg)
    result = dict(
        params_total=total,
        params_matmul=matmul,
        batch=BATCH,
        seq=SEQ,
        measured_steps=len(step_times),
        step_s_median=round(median, 4),
        step_s_p90=round(p90, 4),
        step_s_max=round(max(ordered), 4),
        tokens_per_s=round(tokens_per_s, 1),
        achieved_tflops=round(tokens_per_s * train_flops_per_token(cfg) / 1e12, 3),
    )
    result.update(extra)
    return result


def emit(result):
    """Print the result as the final stdout line, which the sweep runner parses."""
    print("RESULT " + json.dumps(result), flush=True)
