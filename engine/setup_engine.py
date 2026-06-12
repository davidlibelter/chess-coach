"""Download Stockfish into engine/stockfish/ so the rest of the project can use it.

Best-effort: fetches the latest official Stockfish release from GitHub and extracts
the Windows binary. If anything about the release layout changes, it prints clear
manual instructions instead of failing silently.

    python engine/setup_engine.py
"""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import requests

RELEASES_API = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"
TARGET_DIR = Path(__file__).resolve().parent / "stockfish"
TARGET_EXE = TARGET_DIR / "stockfish.exe"

MANUAL_HELP = f"""
Could not auto-download Stockfish. To install it manually:
  1. Go to https://stockfishchess.org/download/  (or the GitHub releases page).
  2. Download the Windows x86-64 build (avx2 if your CPU supports it).
  3. Unzip it and copy the stockfish .exe to:
        {TARGET_EXE}
"""


def _pick_windows_asset(assets: list[dict]) -> dict | None:
    """Choose the best Windows zip asset, preferring avx2 then sse41 then any."""
    windows = [a for a in assets if "windows" in a["name"].lower() and a["name"].lower().endswith(".zip")]
    if not windows:
        return None
    for tag in ("avx2", "sse41", "popcnt"):
        for a in windows:
            if tag in a["name"].lower():
                return a
    return windows[0]


def main() -> int:
    if TARGET_EXE.exists():
        print(f"Stockfish already present: {TARGET_EXE}")
        return 0

    TARGET_DIR.mkdir(parents=True, exist_ok=True)
    try:
        print("Querying latest Stockfish release...")
        resp = requests.get(RELEASES_API, timeout=30)
        resp.raise_for_status()
        asset = _pick_windows_asset(resp.json().get("assets", []))
        if asset is None:
            print(MANUAL_HELP)
            return 1

        print(f"Downloading {asset['name']} ...")
        data = requests.get(asset["browser_download_url"], timeout=300)
        data.raise_for_status()

        with zipfile.ZipFile(io.BytesIO(data.content)) as zf:
            exe_names = [n for n in zf.namelist() if n.lower().endswith(".exe")]
            if not exe_names:
                print(MANUAL_HELP)
                return 1
            with zf.open(exe_names[0]) as src:
                TARGET_EXE.write_bytes(src.read())

        print(f"Installed Stockfish -> {TARGET_EXE}")
        return 0
    except requests.RequestException as exc:
        print(f"Download failed: {exc}")
        print(MANUAL_HELP)
        return 1


if __name__ == "__main__":
    sys.exit(main())
