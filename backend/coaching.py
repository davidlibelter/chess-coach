"""Live time-management coaching logic.

This module is deliberately free of any audio or networking concerns so it can be
unit-tested with a fake clock. It consumes :class:`Snapshot` observations of the
live game (sent by the Chrome extension) and emits escalating alerts when you are
overthinking a move or running low on time.

NOTE: This is *time* coaching only — it never evaluates the position or suggests a
move, which keeps the live half within Chess.com's fair-play rules.
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, Optional

from .config import CoachingConfig


class AlertLevel(IntEnum):
    NONE = 0
    NUDGE = 1
    WARN = 2
    URGENT = 3
    CRITICAL = 4


# Spoken lines per level. The coach picks one at random for variety.
MESSAGES = {
    AlertLevel.NUDGE: [
        "You've spent a while here. Start narrowing it down.",
        "Don't overthink this one.",
        "Pick a candidate move and commit.",
        "Trust your read and start deciding.",
        "You're lingering. Find your move.",
        "Enough analysis. Lock something in soon.",
    ],
    AlertLevel.WARN: [
        "Time check. Make a decision.",
        "That's long enough. Choose a move.",
        "Stop calculating ghosts and move.",
        "You're spending too long. Commit to a plan.",
        "Decide now, the clock's watching.",
        "Wrap it up and play your move.",
    ],
    AlertLevel.URGENT: [
        "Move! Stop wasting your clock!",
        "Play something, now! What are you doing?!",
        "Quit stalling and move it!",
        "Enough! Pick a move and go!",
        "You're bleeding time! Play already!",
        "Stop dithering and make your move!",
    ],
    AlertLevel.CRITICAL: [
        "Move right now or you lose! Go!",
        "You are about to flag! Play a move this instant!",
        "Out of time! Move, move, move!",
        "Stop thinking and slam a move down now!",
        "Clock's almost dead! Move it now!",
        "No time left! Play anything, just move!",
        "Flag warning! Push a move immediately!",
    ],
}


def message_for(level: AlertLevel) -> str:
    return random.choice(MESSAGES[level])


# Spoken lines for the end of a game (win / loss / draw).
OUTCOME_MESSAGES = {
    "win": [
        "Great game! You won that one.",
        "Victory! Well played.",
        "That's a win - nicely done!",
        "You got the job done. Congratulations!",
        "Winner! That's how it's done.",
        "Checkmate's a good look on you. Nice win!",
    ],
    "loss": [
        "You lost that one. Be better.",
        "That's a loss. Sharpen up!",
        "Defeated. Learn from it and come back stronger.",
        "Not good enough that time. Focus up!",
        "You lost. Shake it off and do better next game.",
        "Ugh, that was rough. Tighten up and go again.",
    ],
    "draw": [
        "A draw. You'll take the half point.",
        "Even game - a draw.",
        "Split point. On to the next one.",
    ],
    # Purely celebratory, non-advisory hype for winning material (board-only signal).
    "capture": [
        "Nice, you won material!",
        "Boom! Material in the bank.",
        "Great grab - you're up material!",
        "That's how you win material!",
        "Yes! You came out ahead there.",
    ],
}


def outcome_message(kind: str) -> str:
    return random.choice(OUTCOME_MESSAGES.get(kind, OUTCOME_MESSAGES["draw"]))


@dataclass
class Snapshot:
    """A single observation of the live game, sent by the extension.

    Only clock/turn data is required for time coaching; ``fen`` is optional and
    currently unused live (kept for future features / logging).
    """

    my_turn: bool
    my_time: float          # seconds left on my clock
    opp_time: float = 0.0   # seconds left on opponent's clock
    move_number: int = 0    # full move number (informational)
    ply: int = 0            # half-move counter, used to detect a new move of mine
    increment: float = 0.0  # increment seconds per move (time control)
    base_time: float = 0.0  # base seconds (time control)
    fen: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "Snapshot":
        """Build a Snapshot from a (possibly noisy) JSON payload, ignoring extras."""
        return cls(
            my_turn=bool(data.get("my_turn", False)),
            my_time=float(data.get("my_time", 0.0)),
            opp_time=float(data.get("opp_time", 0.0)),
            move_number=int(data.get("move_number", 0)),
            ply=int(data.get("ply", 0)),
            increment=float(data.get("increment", 0.0)),
            base_time=float(data.get("base_time", 0.0)),
            fen=data.get("fen"),
        )


# Callback the Coach invokes when it wants to alert you: (level, spoken_text).
CoachCallback = Callable[[AlertLevel, str], None]


class Coach:
    """Stateful time-management coach.

    Feed it snapshots via :meth:`update`; call :meth:`tick` on a timer so it can
    catch threshold crossings that happen *between* snapshots (e.g. you sit on a
    move and no new data arrives). It calls ``emit(level, text)`` when it decides
    you need a nudge — at most once per ``reminder_interval_seconds`` unless the
    urgency increases.
    """

    def __init__(
        self,
        config: CoachingConfig,
        emit: CoachCallback,
        clock: Callable[[], float] = time.time,
    ):
        self.cfg = config
        self.emit = emit
        self.now = clock
        self._last_snap: Optional[Snapshot] = None
        self._last_wall: float = 0.0
        self._reset_move()

    def _reset_move(self) -> None:
        self._current_ply: Optional[int] = None
        self._remaining_at_start: Optional[float] = None
        self._last_alert: AlertLevel = AlertLevel.NONE
        self._last_reminder_wall: float = 0.0

    # -- inputs ---------------------------------------------------------------

    def update(self, snap: Snapshot) -> None:
        """Process a fresh observation from the extension."""
        wall = self.now()
        self._last_snap = snap
        self._last_wall = wall

        if not snap.my_turn:
            # Opponent's move — the coach stays quiet and forgets the current move.
            self._reset_move()
            return

        if snap.ply != self._current_ply:
            # A new move of mine has begun; remember the clock we started with.
            self._current_ply = snap.ply
            self._remaining_at_start = snap.my_time
            self._last_alert = AlertLevel.NONE
            self._last_reminder_wall = wall

        elapsed = self._elapsed(snap.my_time)
        self._assess(remaining=snap.my_time, elapsed=elapsed, wall=wall)

    def tick(self, wall: Optional[float] = None) -> None:
        """Re-evaluate using interpolated clock time between snapshots."""
        wall = self.now() if wall is None else wall
        snap = self._last_snap
        if snap is None or not snap.my_turn or self._current_ply is None:
            return
        # While it's our move the clock is ticking; estimate how much is left now.
        remaining = max(0.0, snap.my_time - (wall - self._last_wall))
        self._assess(remaining=remaining, elapsed=self._elapsed(remaining), wall=wall)

    # -- internals ------------------------------------------------------------

    def _elapsed(self, remaining_now: float) -> float:
        if self._remaining_at_start is None:
            return 0.0
        return max(0.0, self._remaining_at_start - remaining_now)

    def _assess(self, remaining: float, elapsed: float, wall: float) -> None:
        cfg = self.cfg
        level = AlertLevel.NONE

        # Time pressure (based on what's left) outranks overthinking.
        if remaining <= cfg.critical_time_seconds:
            level = AlertLevel.CRITICAL
        elif remaining <= cfg.low_time_seconds:
            level = AlertLevel.URGENT
        else:
            over_abs = elapsed >= cfg.overthink_seconds
            over_pct = (
                self._remaining_at_start is not None
                and self._remaining_at_start > 0
                and elapsed >= cfg.overthink_pct * self._remaining_at_start
            )
            if over_abs or over_pct:
                # The longer you sit, the firmer the nudge.
                level = (
                    AlertLevel.WARN
                    if elapsed >= cfg.overthink_seconds * 2
                    else AlertLevel.NUDGE
                )

        if level == AlertLevel.NONE:
            return

        escalated = level > self._last_alert
        due_again = (wall - self._last_reminder_wall) >= cfg.reminder_interval_seconds
        if escalated or due_again:
            self._last_alert = level
            self._last_reminder_wall = wall
            self.emit(level, message_for(level))
