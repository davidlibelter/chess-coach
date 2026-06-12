"""The coaching voice: chimes + spoken lines.

Two kinds of utterance:
  * alert(level, text)    — escalating time-pressure nags (nudge -> critical).
  * announce(kind, text)  — one-off game outcomes (win / loss / draw).

Design goals: non-blocking (speech on a worker thread), graceful degradation if TTS
or winsound is missing, and a single swappable interface (a cloud voice could replace
this class without touching the rest of the app).
"""
from __future__ import annotations

import queue
import threading
from dataclasses import dataclass

from .coaching import AlertLevel
from .config import VoiceConfig

try:  # Windows-only stdlib module for the chime.
    import winsound

    _HAVE_WINSOUND = True
except ImportError:  # pragma: no cover - non-Windows fallback
    winsound = None
    _HAVE_WINSOUND = False


# Urgency chimes (time coaching). Minimal on purpose; only replays on level change.
_CHIMES = {
    AlertLevel.NUDGE: [],                 # speech only, no beep
    AlertLevel.WARN: [(700, 90)],
    AlertLevel.URGENT: [(950, 110)],
    AlertLevel.CRITICAL: [(990, 130), (740, 150)],
}

# Outcome chimes: win = rising major triad, loss = low descending, draw = flat,
# capture = quick upbeat blip.
_OUTCOME_CHIMES = {
    "win": [(523, 140), (659, 140), (784, 240)],
    "loss": [(330, 200), (247, 280)],
    "draw": [(440, 150), (440, 150)],
    "capture": [(784, 90), (1047, 120)],
}


@dataclass
class _SpeakJob:
    text: str
    chime: list           # list of (frequency_hz, duration_ms) tones
    yell: bool = False     # louder + faster delivery
    upper: bool = False    # SHOUT in caps
    dedup_key: object = None  # chime replays only when this key changes; None = always


def _alert_job(level: AlertLevel, text: str) -> _SpeakJob:
    """Build the job for a time-pressure nag (pure — unit-testable)."""
    return _SpeakJob(
        text=text,
        chime=_CHIMES.get(level, []),
        yell=level >= AlertLevel.URGENT,
        upper=level == AlertLevel.CRITICAL,
        dedup_key=level,
    )


def _announce_job(kind: str, text: str) -> _SpeakJob:
    """Build the job for a one-off outcome/capture line (pure — unit-testable)."""
    return _SpeakJob(
        text=text,
        chime=_OUTCOME_CHIMES.get(kind, []),
        yell=(kind == "loss"),
        upper=(kind == "loss"),
        dedup_key=None,
    )


class CoachVoice:
    """Plays chimes and speaks lines on a background worker thread."""

    def __init__(self, config: VoiceConfig):
        self.cfg = config
        self._queue: "queue.Queue[_SpeakJob | None]" = queue.Queue()
        self._worker = threading.Thread(target=self._run, name="CoachVoice", daemon=True)
        self._started = False
        self._last_chime_key: object = object()  # sentinel so the first chime plays
        self._tts_ok = False
        if config.enabled:
            self._worker.start()
            self._started = True

    # -- public API -----------------------------------------------------------

    def alert(self, level: AlertLevel, text: str) -> None:
        """Queue an escalating time-pressure nag. Safe to call from any thread."""
        if not self.cfg.enabled:
            return
        self._queue.put(_alert_job(level, text))

    def announce(self, kind: str, text: str) -> None:
        """Queue a one-off line (kind = 'win' | 'loss' | 'draw' | 'capture')."""
        if not self.cfg.enabled:
            return
        self._queue.put(_announce_job(kind, text))

    def shutdown(self) -> None:
        if self._started:
            self._queue.put(None)  # sentinel
            self._worker.join(timeout=5)

    # -- worker thread --------------------------------------------------------

    def _run(self) -> None:
        self._tts_ok = self._probe_tts()
        while True:
            job = self._queue.get()
            if job is None:  # shutdown sentinel
                break
            try:
                if job.dedup_key is None or job.dedup_key != self._last_chime_key:
                    self._play_pattern(job.chime)
                    self._last_chime_key = job.dedup_key
                self._speak(job)
            except Exception as exc:  # never let the voice thread die mid-game
                print(f"[CoachVoice] error: {exc}  (text: {job.text!r})")

    def _probe_tts(self) -> bool:
        try:
            import pyttsx3  # noqa: F401

            return True
        except Exception as exc:  # pragma: no cover - missing TTS backend
            print(f"[CoachVoice] TTS unavailable ({exc}); falling back to text only.")
            return False

    def _play_pattern(self, pattern: list) -> None:
        if not self.cfg.chime_enabled or not pattern:
            return
        if _HAVE_WINSOUND:
            for freq, dur in pattern:
                winsound.Beep(freq, dur)
        else:  # pragma: no cover - non-Windows
            print("\a", end="", flush=True)

    def _speak(self, job: _SpeakJob) -> None:
        rate = self.cfg.urgent_rate if job.yell else self.cfg.rate
        volume = self.cfg.urgent_volume if job.yell else self.cfg.volume
        text = job.text.upper() if job.upper else job.text

        if not self._tts_ok:  # pragma: no cover - fallback path
            print(f"[Coach says] {text}")
            return

        # Fresh engine per line: reusing one pyttsx3/SAPI5 engine across multiple
        # runAndWait() calls is a known bug where only the first line is spoken.
        import pyttsx3

        engine = pyttsx3.init()
        try:
            if self.cfg.voice_id:
                engine.setProperty("voice", self.cfg.voice_id)
            engine.setProperty("rate", rate)
            engine.setProperty("volume", volume)
            engine.say(text)
            engine.runAndWait()
        finally:
            try:
                engine.stop()
            except Exception:
                pass


if __name__ == "__main__":  # Demo: urgency tiers, then the win/loss/draw announcements.
    import time

    from backend.coaching import message_for, outcome_message

    voice = CoachVoice(VoiceConfig())
    for lvl in (AlertLevel.NUDGE, AlertLevel.WARN, AlertLevel.URGENT, AlertLevel.CRITICAL):
        print(f"-> {lvl.name}")
        voice.alert(lvl, message_for(lvl))
        time.sleep(3)
    for kind in ("win", "loss", "draw"):
        print(f"-> {kind}")
        voice.announce(kind, outcome_message(kind))
        time.sleep(3)
    voice.shutdown()
