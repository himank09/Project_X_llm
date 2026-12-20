"""Model configuration. D6 fixes the main model; TINY is for fast tests."""

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class ModelConfig:
    dim: int = 768
    n_layers: int = 12
    n_heads: int = 12
    ffn_dim: int = 2048
    vocab_size: int = 32768
    max_seq: int = 1024
    norm_eps: float = 1e-5
    rope_base: float = 10000.0

    def __post_init__(self):
        if min(self.dim, self.n_layers, self.n_heads, self.ffn_dim, self.vocab_size, self.max_seq) <= 0:
            raise ValueError(f"all sizes must be positive: {self}")
        if self.dim % self.n_heads or (self.dim // self.n_heads) % 2:
            raise ValueError(f"dim/n_heads must be an even integer for RoPE: {self}")

    @property
    def head_dim(self) -> int:
        return self.dim // self.n_heads

    def param_count(self) -> int:
        """Total parameters with tied embeddings (the embedding is counted once)."""
        d, f = self.dim, self.ffn_dim
        per_layer = 3 * d * d + d * d + 3 * d * f + 2 * d  # wqkv, wo, w1/w2/w3, two norms
        return self.vocab_size * d + self.n_layers * per_layer + d

    def to_w1(self) -> dict:
        """Config dict in the key names Contract W1 (runtime/export.py) expects."""
        return asdict(self)


D6 = ModelConfig()  # 110,119,680 parameters (D6)
TINY = ModelConfig(dim=64, n_layers=2, n_heads=4, ffn_dim=128, vocab_size=512, max_seq=128)
