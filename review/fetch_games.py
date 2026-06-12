"""Fetch finished games from the Chess.com public API.

Docs: https://www.chess.com/news/view/published-data-api

The API is read-only and requires no auth, but it *does* require a descriptive
User-Agent header or it will reject the request. Games come back with full PGN,
including ``[%clk]`` per-move clock comments that the analyzer uses for time stats.
"""
from __future__ import annotations

import requests

BASE = "https://api.chess.com/pub"
# Chess.com asks for a contactable User-Agent; default urllib/requests UAs get blocked.
USER_AGENT = "ChessCoach/0.1 (personal game-review tool)"

_HEADERS = {"User-Agent": USER_AGENT}


class PlayerNotFound(Exception):
    pass


def _get(url: str) -> dict:
    resp = requests.get(url, headers=_HEADERS, timeout=30)
    if resp.status_code == 404:
        raise PlayerNotFound(url)
    resp.raise_for_status()
    return resp.json()


def get_archive_urls(username: str) -> list[str]:
    """Return monthly archive URLs (oldest first) for a player."""
    try:
        data = _get(f"{BASE}/player/{username.lower()}/games/archives")
    except PlayerNotFound:
        raise PlayerNotFound(f"Chess.com user '{username}' not found.")
    return data.get("archives", [])


def fetch_recent_games(username: str, count: int = 1) -> list[dict]:
    """Return up to ``count`` most-recent standard-chess games (newest first).

    Each item is the raw Chess.com game dict (keys include ``pgn``, ``url``,
    ``time_control``, ``rules``, ``white``, ``black``, ``end_time``).
    """
    archives = get_archive_urls(username)
    if not archives:
        return []

    collected: list[dict] = []
    for archive_url in reversed(archives):  # newest month first
        month_games = _get(archive_url).get("games", [])
        for game in reversed(month_games):  # newest game in the month first
            if game.get("rules") != "chess":
                continue  # skip variants (chess960, bughouse, etc.)
            collected.append(game)
            if len(collected) >= count:
                return collected
    return collected


def fetch_game_by_url(username: str, game_url: str) -> dict | None:
    """Find a specific game (by its chess.com URL) in the player's archives."""
    for archive_url in reversed(get_archive_urls(username)):
        for game in _get(archive_url).get("games", []):
            if game.get("url") == game_url:
                return game
    return None
