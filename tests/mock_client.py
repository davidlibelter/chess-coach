"""Pretend to be the Chrome extension so you can hear the coach without a browser.

Simulates a blitz game where you sit on one move and burn your clock down. Start the
backend first (``python -m backend.live_server``), then run this in another terminal.

    python tests/mock_client.py
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import websockets

from backend.config import load_config


async def main() -> None:
    cfg = load_config()
    uri = f"ws://{cfg.server.host}:{cfg.server.port}"
    print(f"Connecting to {uri} ...")

    async with websockets.connect(uri) as ws:
        # Scenario: you have 60s, it's your move, and you don't move for ~55s.
        # The clock ticks down 1s per step; the coach should escalate
        # nudge -> warn -> urgent -> critical as time drains.
        my_time = 60.0
        ply = 14
        print("Simulating you stalling on one move (watch/listen)...")
        while my_time > 1.0:
            payload = {
                "my_turn": True,
                "my_time": my_time,
                "opp_time": 48.0,
                "ply": ply,
                "move_number": 7,
                "increment": 0,
                "base_time": 300,
            }
            await ws.send(json.dumps(payload))
            await asyncio.sleep(1.0)
            my_time -= 1.0

        print("Done. (You finally moved.)")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, OSError) as exc:
        print(f"Stopped: {exc}")
