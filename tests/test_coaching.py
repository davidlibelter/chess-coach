"""Unit tests for the time-coaching logic, using a fake clock (no real waiting).

    python -m pytest tests/test_coaching.py      (or just run this file)
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.coaching import AlertLevel, Coach, Snapshot
from backend.config import CoachingConfig


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def make_coach():
    events = []
    clock = FakeClock()
    coach = Coach(CoachingConfig(), emit=lambda lvl, msg: events.append((lvl, msg)), clock=clock)
    return coach, events, clock


def test_no_alert_when_moving_quickly():
    coach, events, clock = make_coach()
    coach.update(Snapshot(my_turn=True, my_time=120, ply=10))
    clock.advance(3)
    coach.update(Snapshot(my_turn=True, my_time=117, ply=10))
    assert events == []


def test_overthinking_triggers_nudge():
    coach, events, clock = make_coach()
    coach.update(Snapshot(my_turn=True, my_time=120, ply=10))
    clock.advance(26)
    # Spent 26s on the move (> overthink_seconds=25) but plenty of clock left.
    coach.update(Snapshot(my_turn=True, my_time=94, ply=10))
    assert events, "expected a nudge after overthinking"
    assert events[-1][0] == AlertLevel.NUDGE


def test_low_time_is_urgent_and_critical():
    coach, events, clock = make_coach()
    coach.update(Snapshot(my_turn=True, my_time=28, ply=10))  # <= low_time_seconds=30
    assert events[-1][0] == AlertLevel.URGENT
    clock.advance(7)
    coach.update(Snapshot(my_turn=True, my_time=8, ply=10))   # <= critical=10
    assert events[-1][0] == AlertLevel.CRITICAL


def test_opponent_turn_silences_and_resets():
    coach, events, clock = make_coach()
    coach.update(Snapshot(my_turn=True, my_time=25, ply=10))  # urgent
    n = len(events)
    coach.update(Snapshot(my_turn=False, my_time=25, ply=11))  # opponent moves
    clock.advance(10)
    coach.tick()
    assert len(events) == n, "coach should be silent on opponent's turn"


def test_reminders_are_rate_limited():
    coach, events, clock = make_coach()
    coach.update(Snapshot(my_turn=True, my_time=25, ply=10))  # first urgent
    first = len(events)
    clock.advance(1)
    coach.tick()  # too soon (reminder_interval=6s) and no escalation
    assert len(events) == first
    clock.advance(6)
    coach.tick()  # now a reminder is due
    assert len(events) == first + 1


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("All coaching tests passed.")
