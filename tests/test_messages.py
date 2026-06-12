"""Tests for outcome/capture message pools and the voice job-building.

Verifies the win/loss/draw/capture lines exist and that each maps to the right
chime + delivery (yell/caps) — without playing any audio.

    python tests/test_messages.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.audio import _CHIMES, _OUTCOME_CHIMES, _alert_job, _announce_job
from backend.coaching import OUTCOME_MESSAGES, AlertLevel, message_for, outcome_message


def test_all_pools_have_lines():
    for kind in ("win", "loss", "draw", "capture"):
        assert OUTCOME_MESSAGES.get(kind), f"missing {kind} lines"
        for _ in range(20):
            assert outcome_message(kind) in OUTCOME_MESSAGES[kind]


def test_capture_chime_and_tone():
    # The capture cheer should be upbeat: its own chime, not yelled.
    job = _announce_job("capture", "nice")
    assert job.chime == _OUTCOME_CHIMES["capture"], "capture chime not wired"
    assert job.chime, "capture chime is empty"
    assert job.yell is False and job.upper is False, "capture should be celebratory, not yelled"


def test_loss_is_yelled_win_is_not():
    loss = _announce_job("loss", "be better")
    assert loss.yell is True and loss.upper is True
    assert loss.chime == _OUTCOME_CHIMES["loss"]
    win = _announce_job("win", "gg")
    assert win.yell is False and win.upper is False
    assert win.chime == _OUTCOME_CHIMES["win"]


def test_alert_jobs_escalate():
    crit = _alert_job(AlertLevel.CRITICAL, "move")
    assert crit.yell is True and crit.upper is True
    assert crit.chime == _CHIMES[AlertLevel.CRITICAL]
    nudge = _alert_job(AlertLevel.NUDGE, "hmm")
    assert nudge.yell is False and nudge.upper is False
    assert nudge.chime == _CHIMES[AlertLevel.NUDGE]  # empty list = no beep on a nudge


def test_message_for_returns_known_line():
    line = message_for(AlertLevel.URGENT)
    assert isinstance(line, str) and line


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")
    print("All message tests passed.")
