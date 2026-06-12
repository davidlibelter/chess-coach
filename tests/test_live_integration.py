"""Integration test: snapshot/event -> websocket -> Coach/Voice.

Validates the live wiring end-to-end over a real (localhost) websocket, without
needing audio. A capturing emit stands in for time-pressure nags, and a fake voice
captures game-outcome announcements.

    python tests/test_live_integration.py
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import websockets

from backend.coaching import AlertLevel, Coach
from backend.config import CoachingConfig
from backend.live_server import _handle_connection, _ticker

HOST, PORT = "127.0.0.1", 8799


class _FakeVoice:
    def __init__(self, sink):
        self.sink = sink

    def announce(self, kind, text):
        self.sink.append((kind, text))


async def _run() -> None:
    captured: list[tuple[AlertLevel, str]] = []
    announced: list[tuple[str, str]] = []
    coach = Coach(CoachingConfig(), emit=lambda lvl, msg: captured.append((lvl, msg)))
    voice = _FakeVoice(announced)

    server = await websockets.serve(
        lambda ws: _handle_connection(ws, coach, voice), HOST, PORT
    )
    ticker = asyncio.create_task(_ticker(coach, 0.2))
    try:
        async with websockets.connect(f"ws://{HOST}:{PORT}") as ws:
            # 1) Long think with plenty of clock -> NUDGE.
            await ws.send(json.dumps({"my_turn": True, "my_time": 100, "ply": 8}))
            await ws.send(json.dumps({"my_turn": True, "my_time": 70, "ply": 8}))
            await asyncio.sleep(0.2)
            # 2) Critically low time -> CRITICAL.
            await ws.send(json.dumps({"my_turn": True, "my_time": 8, "ply": 10}))
            await asyncio.sleep(0.2)
            # 3) You win material -> a capture cheer.
            await ws.send(json.dumps({"type": "good_capture", "amount": 5}))
            await asyncio.sleep(0.1)
            # 4) Game over -> a "win" announcement.
            await ws.send(json.dumps({"type": "game_over", "result": "win"}))
            await asyncio.sleep(0.2)

        levels = [lvl for lvl, _ in captured]
        assert captured, "no alerts were emitted over the socket"
        assert AlertLevel.NUDGE in levels, f"expected a nudge, got {[l.name for l in levels]}"
        assert AlertLevel.CRITICAL in levels, f"expected critical, got {[l.name for l in levels]}"
        print("PASS test_live_integration: emitted", [l.name for l in levels])

        kinds = [k for k, _ in announced]
        assert "capture" in kinds, f"expected capture cheer, got {announced}"
        assert "win" in kinds, f"expected win announcement, got {announced}"
        print("PASS announcements:", kinds)

        # The socket is now closed (tab closed / game over). The ticker must NOT
        # keep nagging from the last state.
        n = len(captured)
        await asyncio.sleep(0.6)
        assert len(captured) == n, f"coach kept alerting after disconnect: {captured[n:]}"
        print("PASS disconnect-silence: no alerts after the game/tab ended")
    finally:
        ticker.cancel()
        server.close()
        await server.wait_closed()


if __name__ == "__main__":
    asyncio.run(_run())
