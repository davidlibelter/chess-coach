"""Post-game review command line.

Examples:
    python -m review.cli                      # review your most recent game
    python -m review.cli --games 3            # review your last 3 games
    python -m review.cli --depth 20           # deeper (more accurate) analysis
    python -m review.cli --user someoneelse   # review a different account
    python -m review.cli --save               # also write reports to review/reports/

Depth is the "engine depth slider": higher = more accurate but slower.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import chess.engine

from backend.config import PROJECT_ROOT, load_config, resolve_engine_path
from .analyze import analyze_game
from .fetch_games import PlayerNotFound, fetch_recent_games
from .report import build_report

REPORTS_DIR = PROJECT_ROOT / "review" / "reports"


def parse_args(argv: list[str], cfg) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Review your Chess.com games with Stockfish.")
    p.add_argument("--user", default=cfg.review.username,
                   help="Chess.com username (default from config.local.json).")
    p.add_argument("--games", type=int, default=cfg.review.games,
                   help="How many recent games to review.")
    p.add_argument("--depth", type=int, default=cfg.engine.depth,
                   help="Engine search depth (the depth slider). Higher = slower, more accurate.")
    p.add_argument("--movetime", type=int, default=cfg.engine.movetime_ms,
                   help="If > 0, cap analysis at this many ms per move instead of fixed depth.")
    p.add_argument("--save", action="store_true",
                   help="Also write each report to review/reports/.")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    cfg = load_config()
    args = parse_args(argv if argv is not None else sys.argv[1:], cfg)

    if not args.user:
        print("No username. Pass --user or set review.username in config.local.json.")
        return 2

    engine_path = resolve_engine_path(cfg)
    if not engine_path:
        print("Stockfish not found. Run:  python engine/setup_engine.py")
        return 2

    try:
        print(f"Fetching {args.games} recent game(s) for '{args.user}'...")
        games = fetch_recent_games(args.user, args.games)
    except PlayerNotFound as exc:
        print(exc)
        return 1

    if not games:
        print("No standard-chess games found for that account.")
        return 1

    if args.save:
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Analyzing at depth {args.depth} (this can take a bit per game)...\n")
    with chess.engine.SimpleEngine.popen_uci(engine_path) as engine:
        for i, game in enumerate(games, 1):
            ga = analyze_game(
                game["pgn"], args.user, engine, cfg.review,
                depth=args.depth, movetime_ms=args.movetime,
            )
            report = build_report(ga)
            print(report)
            print()
            if args.save:
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                out = REPORTS_DIR / f"review-{args.user}-{stamp}-{i}.txt"
                out.write_text(report, encoding="utf-8")
                print(f"  saved -> {out}\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
