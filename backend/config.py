"""Configuration for the Chess Coach backend.

All tunable values live here as dataclasses with sensible defaults. A local
``config.local.json`` at the project root (gitignored) can override any field
without editing code, e.g.::

    {
      "coaching": {"overthink_seconds": 20},
      "voice": {"volume": 0.8},
      "engine": {"depth": 16}
    }
"""
from __future__ import annotations

import json
import shutil
from dataclasses import dataclass, field, asdict, fields
from pathlib import Path

# Project root = the folder that contains this `backend/` package.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_ENGINE_PATH = PROJECT_ROOT / "engine" / "stockfish" / "stockfish.exe"
LOCAL_CONFIG_PATH = PROJECT_ROOT / "config.local.json"


@dataclass
class CoachingConfig:
    """Thresholds for the live time-management coach.

    Defaults are tuned for blitz (e.g. 5+0 / 3+2). They are time-control aware at
    runtime via :meth:`scaled_for`, but these absolute values are the baseline.
    """

    # "Overthinking" the current move (measured in seconds spent on this move).
    overthink_seconds: float = 25.0
    # ...or spending more than this fraction of the clock you had when the move began.
    overthink_pct: float = 0.25

    # Time-pressure thresholds (measured against the clock you have left).
    low_time_seconds: float = 30.0
    critical_time_seconds: float = 10.0

    # Don't repeat the same nag more often than this (seconds).
    reminder_interval_seconds: float = 6.0


@dataclass
class VoiceConfig:
    enabled: bool = True
    chime_enabled: bool = True
    # pyttsx3 properties. rate ~ words/min; volume 0.0-1.0.
    rate: int = 185
    volume: float = 0.9
    # When yelling (URGENT/CRITICAL) we bump these — fast + max volume:
    urgent_rate: int = 225
    urgent_volume: float = 1.0
    # Voice id (None = system default). Set via tests/list_voices if you want a specific one.
    voice_id: str | None = None


@dataclass
class EngineConfig:
    path: str = str(DEFAULT_ENGINE_PATH)
    depth: int = 16          # the "depth slider" for post-game review (1-20+)
    movetime_ms: int = 0     # if > 0, cap analysis time per move instead of fixed depth


@dataclass
class ReviewConfig:
    username: str = ""   # your Chess.com username (for the post-game review)
    games: int = 1       # how many recent games to analyze by default

    # Centipawn-loss thresholds for classifying a move (mover's perspective).
    inaccuracy_cp: int = 50
    mistake_cp: int = 120
    blunder_cp: int = 300

    # A "great move" = the engine's best move when the 2nd-best was at least this
    # much worse (i.e. you found a precise / only move), and you're not losing.
    great_gap_cp: int = 150


@dataclass
class ServerConfig:
    host: str = "127.0.0.1"
    port: int = 8765
    tick_interval: float = 1.0   # how often the coach re-checks between snapshots


@dataclass
class AppConfig:
    coaching: CoachingConfig = field(default_factory=CoachingConfig)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    engine: EngineConfig = field(default_factory=EngineConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    review: ReviewConfig = field(default_factory=ReviewConfig)


def _apply_overrides(obj, overrides: dict) -> None:
    """Recursively apply a dict of overrides onto a dataclass instance."""
    valid = {f.name for f in fields(obj)}
    for key, value in overrides.items():
        if key not in valid:
            raise ValueError(f"Unknown config key: {key!r}")
        current = getattr(obj, key)
        if hasattr(current, "__dataclass_fields__") and isinstance(value, dict):
            _apply_overrides(current, value)
        else:
            setattr(obj, key, value)


def load_config(path: Path | None = None) -> AppConfig:
    """Load defaults, then merge ``config.local.json`` if present."""
    cfg = AppConfig()
    path = path or LOCAL_CONFIG_PATH
    if path.exists():
        try:
            overrides = json.loads(path.read_text(encoding="utf-8"))
            _apply_overrides(cfg, overrides)
        except (json.JSONDecodeError, ValueError) as exc:
            raise SystemExit(f"Invalid {path.name}: {exc}")
    return cfg


def as_dict(cfg: AppConfig) -> dict:
    return asdict(cfg)


def resolve_engine_path(cfg: AppConfig | None = None) -> str | None:
    """Return a usable Stockfish path: the configured one, else one on PATH."""
    cfg = cfg or load_config()
    if Path(cfg.engine.path).exists():
        return cfg.engine.path
    return shutil.which("stockfish")
