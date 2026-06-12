"""Confirm Stockfish + python-chess are wired up correctly.

Evaluates the opening position and prints the engine's eval + best move.

    python tests/smoke_test_engine.py
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

# Make the project root importable when run as a script.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chess
import chess.engine

from backend.config import load_config


def find_engine() -> str | None:
    cfg = load_config()
    if Path(cfg.engine.path).exists():
        return cfg.engine.path
    return shutil.which("stockfish")


def main() -> int:
    path = find_engine()
    if not path:
        print("Stockfish not found. Run:  python engine/setup_engine.py")
        return 1

    board = chess.Board()
    with chess.engine.SimpleEngine.popen_uci(path) as engine:
        info = engine.analyse(board, chess.engine.Limit(depth=15))
        score = info["score"].white()
        best = info.get("pv", [None])[0]
        print(f"Engine: {path}")
        print(f"Start position eval (White POV): {score}")
        print(f"Suggested first move: {board.san(best) if best else 'n/a'}")
    print("Smoke test passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
