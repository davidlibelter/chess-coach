# Chess Coach

A personal chess coach for **Chess.com live games**. It has two halves:

1. **Live time-coach** *(safe, runs while you play)* — a Chrome extension reads your
   board and clocks and streams them to a local Python backend, which warns you when
   you're spending too long on a move or running low on time. It plays a **chime** and
   a **spoken alert** (offline text-to-speech) that escalates from a gentle nudge to
   *yelling at you to move*.
2. **Post-game review** *(runs after the game)* — pulls your finished games from the
   Chess.com public API and runs **Stockfish** on every move to show blunders,
   mistakes, and how your time use correlated with your mistakes. Engine depth is
   configurable.

## Fair play

The live half intentionally gives **time-management coaching only** — never move
suggestions. Getting engine help on your moves during a live game violates Chess.com's
fair-play policy and can get your account banned. Engine analysis is restricted to the
**post-game review**, which is allowed and is how you actually improve.

## Project layout

```
backend/      Live coaching server (websocket), time logic, and the voice/chime
review/       Post-game Stockfish analysis from Chess.com PGNs
extension/    Chrome extension that reads the live board + clocks  (milestone 3)
engine/       Stockfish binary lives here (auto-downloaded)
tests/        Smoke tests + unit tests
Project Context/   Daily session notes
```

## Easiest way to run (Windows)

Double-click **`Chess Coach.bat`** — no terminal typing needed. It gives you a menu:

```
  1.  Start LIVE time-coach (run while you play)
  2.  Review my latest game
  3.  Review my last N games (choose depth)
  4.  Test the coaching VOICE
  5.  Test live coach with a SIMULATED game
  6.  Run the test suite
  7.  Quit
```

(The launcher is a separate program from the Chrome extension by design: a browser
extension can't start a local process, so the backend runs on its own and the
extension will connect to it.)

## Setup

```powershell
# 1. (optional) create a virtual environment
python -m venv .venv ; .\.venv\Scripts\Activate.ps1

# 2. install dependencies
pip install -r requirements.txt

# 3. download Stockfish into engine/stockfish/
python engine/setup_engine.py

# 4. confirm the engine works
python tests/smoke_test_engine.py
```

## Try the live coaching voice right now (no browser needed)

In one terminal, start the backend:

```powershell
python -m backend.live_server
```

In a second terminal, run the mock game that pretends you're burning your clock:

```powershell
python tests/mock_client.py
```

You should hear the chime and the coach escalate from a nudge to yelling.

## Chrome extension (live board reader)

The extension in `extension/` reads your live Chess.com board + clocks and streams
them to the backend. To install it (unpacked, developer mode):

1. Start the backend: `python -m backend.live_server` (or `Chess Coach.bat` → option 1).
2. In Chrome, open `chrome://extensions`, turn on **Developer mode** (top-right).
3. Click **Load unpacked** and select the `extension/` folder.
4. Open a live game on chess.com. A small status box appears top-right; the popup
   shows whether the backend is connected.

**Verifying / fixing the board reader:** chess.com changes its HTML over time, so the
selectors may need updating. Open the game tab's DevTools console (F12) — the extension
logs `[ChessCoach] board detected. myTime=… oppTime=… myTurn=…` once it reads the board.
If those values look wrong, every selector lives in **`extension/selectors.js`** (the only
file you should need to edit). Set `CC_DEBUG = true` in `extension/content.js` to log every
snapshot.

## Status

- [x] **Foundations** — Stockfish + python-chess pipeline.
- [x] **Post-game review** — Chess.com API → per-move Stockfish analysis, blunder/mistake/
      inaccuracy breakdown *with explanations*, time-vs-mistakes stats, and "great moves".
- [x] **Chrome extension** — live board/clock reader → backend over WebSocket, overlay, popup.
- [x] **Live coaching voice** — escalating time-pressure nags, win/loss/draw announcements,
      and a fair-play-safe material cheer (board-only, no engine).
- [ ] **Polish** — depth-slider web UI, cross-game trends, win%-based classification,
      optional LLM / cloud-voice upgrades.

See `Project Context/` for the full development log.

## Tests

```powershell
python tests/test_coaching.py          # time-coaching logic
python tests/test_messages.py          # voice lines + chimes
python tests/test_live_integration.py  # end-to-end over a websocket
node tests/test_extension.js           # extension logic (material, cheer, result parsing)
```

Or run them all via `Chess Coach.bat` → option 6. Current milestone progress is tracked at
the bottom of the latest session note.
