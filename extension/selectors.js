/*
 * selectors.js — ALL Chess.com DOM knowledge lives here.
 *
 * Chess.com changes its markup periodically. When the coach stops reading the
 * board or clocks, this is the ONLY file you should need to touch: update the
 * selector arrays below (they're tried in order until one matches).
 *
 * Square encoding: pieces carry a class like "square-51" meaning file 5 (e),
 * rank 1 -> e1. Piece class like "wp" / "bq" = color(w|b) + type(p,n,b,r,q,k).
 */

const CC_SELECTORS = {
  // The board container element.
  board: ["wc-chess-board", "chess-board", "#board-single", ".board"],
  // Your clock (bottom of the board) — tried in order.
  clockBottom: [
    ".clock-bottom",
    "#board-layout-player-bottom .clock-component",
    "[class*='clock'][class*='bottom']",
  ],
  // Opponent clock (top of the board).
  clockTop: [
    ".clock-top",
    "#board-layout-player-top .clock-component",
    "[class*='clock'][class*='top']",
  ],
  // The time text inside a clock element.
  clockTime: [".clock-time-monospace", ".clock-time", "[class*='clock-time']"],
  // Class that marks whose clock is currently running.
  activeTurn: "clock-player-turn",
  // Individual pieces on the board.
  piece: ".piece",
  // Elements that appear when a game has ended (used to hide the overlay fast).
  gameOver: [
    ".game-over-modal-content",
    ".game-over-modal",
    "[class*='game-over-modal']",
    ".game-over-header-component",
  ],
};

function ccFirst(selectors, root) {
  root = root || document;
  for (const s of selectors) {
    const el = root.querySelector(s);
    if (el) return el;
  }
  return null;
}

function ccParseClock(text) {
  if (!text) return null;
  const parts = text.trim().split(":").map((p) => p.trim());
  let sec;
  if (parts.length === 3) {
    sec = (+parts[0]) * 3600 + (+parts[1]) * 60 + parseFloat(parts[2]);
  } else if (parts.length === 2) {
    sec = (+parts[0]) * 60 + parseFloat(parts[1]);
  } else {
    sec = parseFloat(parts[0]);
  }
  return isNaN(sec) ? null : sec;
}

function ccClockSeconds(compEl) {
  if (!compEl) return null;
  for (const s of CC_SELECTORS.clockTime) {
    const t = compEl.querySelector(s);
    if (t && t.textContent.trim()) return ccParseClock(t.textContent);
  }
  return ccParseClock(compEl.textContent);
}

function ccHasTurn(compEl) {
  if (!compEl) return false;
  const cls = CC_SELECTORS.activeTurn;
  if (compEl.classList && compEl.classList.contains(cls)) return true;
  if (compEl.querySelector("." + cls)) return true;
  return compEl.closest("." + cls) != null;
}

function ccReadBoard(boardEl) {
  // Returns a map "fileRank" -> FEN piece char (e.g. {"51":"K", "58":"k"}).
  const grid = {};
  boardEl.querySelectorAll(CC_SELECTORS.piece).forEach((el) => {
    let sq = null;
    let pc = null;
    el.className.split(/\s+/).forEach((c) => {
      if (/^square-\d{2}$/.test(c)) sq = c.slice(7);
      else if (/^[wb][pnbrqk]$/.test(c)) pc = c;
    });
    if (sq && pc) {
      const ch = pc[0] === "w" ? pc[1].toUpperCase() : pc[1].toLowerCase();
      grid[sq] = ch;
    }
  });
  return grid;
}

const CC_PIECE_VALUES = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 0 };

// Your material minus the opponent's, from the board only (no engine). Public info.
function ccRelMaterial(grid, userColor) {
  let mine = 0;
  let opp = 0;
  for (const k in grid) {
    const ch = grid[k];
    const val = CC_PIECE_VALUES[ch.toLowerCase()] || 0;
    const color = ch === ch.toUpperCase() ? "white" : "black";
    if (color === userColor) mine += val;
    else opp += val;
  }
  return mine - opp;
}

// --- Live material-cheer decision (pure, so it can be unit-tested) -----------
function ccNewCaptureState() {
  return { material: null, stableSince: 0, baseline: null };
}

// Update the cheer state with the current material and time. Returns the amount
// of material to cheer (> 0) or 0. Cheers only once the material has held steady
// for `stableMs` (so it never fires mid-exchange) and only on a net gain of at
// least `threshold` vs the last baseline.
function ccCaptureStep(state, mat, now, opts) {
  const stableMs = (opts && opts.stableMs) || 1200;
  const threshold = (opts && opts.threshold) || 2;
  if (state.baseline === null) {
    state.baseline = mat;
    state.material = mat;
    state.stableSince = now;
  }
  if (mat !== state.material) {
    state.material = mat;
    state.stableSince = now; // material changed -> not settled yet
  }
  if (now - state.stableSince < stableMs) return 0;
  if (mat - state.baseline >= threshold) {
    const won = mat - state.baseline;
    state.baseline = mat;
    return won;
  }
  if (mat < state.baseline) state.baseline = mat; // fell behind; lower the bar
  return 0;
}

function ccBoardSignature(grid) {
  return Object.keys(grid)
    .sort()
    .map((k) => k + grid[k])
    .join("");
}

function ccPlacementFen(grid) {
  const rows = [];
  for (let r = 8; r >= 1; r--) {
    let row = "";
    let empty = 0;
    for (let f = 1; f <= 8; f++) {
      const ch = grid["" + f + r];
      if (ch) {
        if (empty) {
          row += empty;
          empty = 0;
        }
        row += ch;
      } else {
        empty++;
      }
    }
    if (empty) row += empty;
    rows.push(row);
  }
  return rows.join("/");
}

function ccVisible(el) {
  return !!(el && (el.offsetParent !== null || el.getClientRects().length));
}

// True if chess.com is currently showing a game-over dialog.
function ccIsGameOver() {
  for (const s of CC_SELECTORS.gameOver) {
    if (ccVisible(document.querySelector(s))) return true;
  }
  return false;
}

// Which colour you are playing (chess.com flips the board when you're Black).
function ccUserColor() {
  const board = ccFirst(CC_SELECTORS.board);
  if (board && board.classList && board.classList.contains("flipped")) return "black";
  return "white";
}

// Read the game result from your perspective: "win" | "loss" | "draw" | null.
function ccReadResult() {
  if (!ccIsGameOver()) return null;
  let text = "";
  for (const s of CC_SELECTORS.gameOver) {
    const el = document.querySelector(s);
    if (ccVisible(el)) text += " " + el.textContent.toLowerCase();
  }
  if (!text.trim()) return null;
  if (/draw|stalemate|insufficient|repetition|agreement|50.move/.test(text) && !/won|win/.test(text)) {
    return "draw";
  }
  const me = ccUserColor();
  const opp = me === "white" ? "black" : "white";
  if (new RegExp(me + " won").test(text) || /you won|you win/.test(text)) return "win";
  if (new RegExp(opp + " won").test(text) || /you lost|you lose/.test(text)) return "loss";
  return null;
}

// Read the whole live game state in one go. Returns {present:false} if no board.
function ccReadGameState() {
  const board = ccFirst(CC_SELECTORS.board);
  if (!board) return { present: false };

  const bottom = ccFirst(CC_SELECTORS.clockBottom);
  const top = ccFirst(CC_SELECTORS.clockTop);
  const grid = ccReadBoard(board);

  return {
    present: true,
    myTime: ccClockSeconds(bottom),
    oppTime: ccClockSeconds(top),
    myTurn: ccHasTurn(bottom),
    signature: ccBoardSignature(grid),
    fen: ccPlacementFen(grid),
    material: ccRelMaterial(grid, ccUserColor()),
  };
}
