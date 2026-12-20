"""Run all Contract A1 generators deterministically to rebuild all 6 JSONL files."""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import gen_design  # noqa: E402
import gen_physics  # noqa: E402
import gen_safety  # noqa: E402


def main() -> None:
    gen_physics.main()
    gen_design.main()
    gen_safety.main()


if __name__ == "__main__":
    main()
