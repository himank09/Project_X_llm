# Contract T1: BPE tokenizer (chunk C2)

- **Owner:** Antigravity
- **Folder:** `tokenizer/` (the only folder this chunk may write to)
- **Status:** confirmed by Himank on 2026-12-19
- **Off limits:** `bench/`, `results/`, `model/`, `train/`, `eval/`, `contracts/`, `.venv/`, and the shared docs (`PROJECT_NOTES.md`, `CHANGELOG.md`, `FILE_INDEX.md`). Report changes to them in `tokenizer/REPORT.md` instead of editing them.

## What to build

A byte-level BPE tokenizer written from scratch, with no tokenizer libraries (no `tokenizers`, `tiktoken`, or `sentencepiece`). Allowed dependencies are the Python standard library and `numpy` from the project venv (`.venv/bin/python`). Don't install anything new.

## Interface (exact)

```python
# tokenizer/bpe.py
class Tokenizer:
    SPECIAL_TOKENS = ["<|bos|>", "<|eos|>", "<|user|>", "<|assistant|>", "<|pad|>"]

    @classmethod
    def train(cls, text_iter, vocab_size: int, verbose: bool = False) -> "Tokenizer": ...
    def encode(self, text: str, allow_special: bool = False) -> list[int]: ...
    def decode(self, ids: list[int]) -> str: ...
    def save(self, path: str) -> None: ...   # one JSON file
    @classmethod
    def load(cls, path: str) -> "Tokenizer": ...
    @property
    def vocab_size(self) -> int: ...
    def special_id(self, token: str) -> int: ...
```

**Rules:**
- **ID layout:** IDs 0–255 are raw bytes. Merges come next, then the special tokens at the end, so `vocab_size` includes the specials.
- **Pre-splitting:** split text before merging with a regex using stdlib `re` (letters, digits, punctuation, and whitespace runs) so merges never cross word boundaries. Digits are split one at a time so arithmetic stays learnable.
- **Special tokens:** with `allow_special=False`, a special-token string in the input is encoded as ordinary text, never as its special ID.
- **Round trip:** `decode(encode(x)) == x` for every valid UTF-8 string, including emoji, CJK, LaTeX, code, tabs, and `\r\n`.
- **Determinism:** the same input and `vocab_size` always give a byte-identical saved file. Ties between merges are broken by the lowest pair.

## Tests (`tokenizer/test_bpe.py`, runs with `python -m pytest tokenizer` in under 75 s)

1. **Round trip:** `decode(encode(x)) == x` over a fixed set of 200 or more varied strings, including the edge cases above.
2. **Determinism:** training twice on the same input gives byte-identical saved JSON.
3. **Save/load:** a saved and reloaded tokenizer gives identical IDs.
4. **Special tokens:** they appear only with `allow_special=True`, and `special_id` returns the right IDs.
5. **Hand-checked merges:** on a tiny hand-made corpus, the first merges match the expected list, worked out by hand in the test.

If `pytest` isn't in the venv, tell Himank rather than installing it, or use stdlib `unittest`.

## Report back (`tokenizer/REPORT.md`)

- Measured on this Mac, not estimated:
  - time to train a vocabulary of 8k and of 32k on a 10 MB text sample (any public-domain text you already have on disk; don't download anything over 200 MB);
  - encode throughput in MB/s;
  - compression in bytes per token.
- The worst case of each, not just the average.
- Anything left unfinished, and every shortcut taken.

## Done means

The interface above matches exactly, all tests pass, the actual pytest output is pasted in `REPORT.md`, and nothing outside `tokenizer/` has changed.
