"""Live coaching websocket server.

Receives JSON game snapshots from the Chrome extension and drives the time coach,
which in turn triggers the voice. Run with::

    python -m backend.live_server

Snapshot payloads look like::

    {"my_turn": true, "my_time": 42.0, "opp_time": 55.0,
     "ply": 14, "move_number": 7, "increment": 0, "base_time": 300}
"""
from __future__ import annotations

import asyncio
import json

import websockets

from .audio import CoachVoice
from .coaching import Coach, Snapshot, outcome_message
from .config import load_config


async def _handle_connection(ws, coach: Coach, voice: CoachVoice) -> None:
    print(f"[live] extension connected: {ws.remote_address}")
    try:
        async for raw in ws:
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("type") == "game_over":
                result = data.get("result")
                if result in ("win", "loss", "draw"):
                    print(f"[live] game over: {result}")
                    voice.announce(result, outcome_message(result))
                coach.update(Snapshot(my_turn=False, my_time=0.0))  # silence nags
                continue
            if isinstance(data, dict) and data.get("type") == "good_capture":
                print(f"[live] won material (+{data.get('amount')})")
                voice.announce("capture", outcome_message("capture"))
                continue
            coach.update(Snapshot.from_dict(data))
    except websockets.ConnectionClosed:
        pass
    finally:
        # Silence the coach so the ticker doesn't keep nagging after the tab closes.
        coach.update(Snapshot(my_turn=False, my_time=0.0))
        print("[live] extension disconnected")


async def _ticker(coach: Coach, interval: float) -> None:
    while True:
        await asyncio.sleep(interval)
        coach.tick()


async def main() -> None:
    cfg = load_config()
    voice = CoachVoice(cfg.voice)
    coach = Coach(cfg.coaching, emit=voice.alert)

    print(f"[live] coach listening on ws://{cfg.server.host}:{cfg.server.port}")
    print("[live] start a game (or run tests/mock_client.py) — Ctrl+C to stop.")
    async with websockets.serve(
        lambda ws: _handle_connection(ws, coach, voice),
        cfg.server.host,
        cfg.server.port,
    ):
        try:
            await _ticker(coach, cfg.server.tick_interval)
        finally:
            voice.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[live] stopped.")
