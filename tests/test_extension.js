/*
 * Node tests for the extension's pure logic (no browser needed).
 * Covers: material counting, the live capture-cheer decision (incl. debounce),
 * and game-result parsing. Run:
 *
 *     node tests/test_extension.js
 */
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ctx = { console };
vm.createContext(ctx);
vm.runInContext(
  fs.readFileSync(path.join(__dirname, "..", "extension", "selectors.js"), "utf8"),
  ctx
);

let passed = 0;
function eq(actual, expected, label) {
  const a = JSON.stringify(actual);
  const e = JSON.stringify(expected);
  if (a !== e) throw new Error(`FAIL ${label}: got ${a}, expected ${e}`);
  passed++;
}

// --- clock + FEN regression --------------------------------------------------
eq(ctx.ccParseClock("2:01.5"), 121.5, "clock m:ss.t");
eq(ctx.ccParseClock("1:23:45"), 5025, "clock h:mm:ss");
eq(ctx.ccPlacementFen({ "51": "K", "58": "k", "11": "R" }), "4k3/8/8/8/8/8/8/R3K3", "placement");

// --- material counting -------------------------------------------------------
eq(ctx.ccRelMaterial({ "11": "R" }, "white"), 5, "rook up (white)");
eq(ctx.ccRelMaterial({ "11": "R" }, "black"), -5, "rook up but I'm black");
eq(ctx.ccRelMaterial({ "11": "Q", "88": "q" }, "white"), 0, "queens balanced");
eq(ctx.ccRelMaterial({ "11": "N", "22": "P", "88": "r" }, "white"), 3 + 1 - 5, "down the exchange-ish");

// --- capture cheer: fires once, after the position settles -------------------
(() => {
  const s = ctx.ccNewCaptureState();
  const o = { stableMs: 1000, threshold: 2 };
  const step = (mat, t) => ctx.ccCaptureStep(s, mat, t, o);
  eq(step(0, 0), 0, "start: no cheer");
  eq(step(3, 100), 0, "just captured: not settled yet");
  eq(step(3, 900), 0, "still within debounce window");
  eq(step(3, 1200), 3, "settled net +3: cheer once");
  eq(step(3, 1500), 0, "no repeat cheer for same material");
})();

// --- capture cheer: an even trade mid-exchange must NOT cheer -----------------
(() => {
  const s = ctx.ccNewCaptureState();
  const o = { stableMs: 1000, threshold: 2 };
  const step = (mat, t) => ctx.ccCaptureStep(s, mat, t, o);
  step(0, 0);
  eq(step(9, 100), 0, "grabbed the queen (not settled)");
  eq(step(0, 300), 0, "opponent recaptured within window");
  eq(step(0, 1400), 0, "settled back to even: no false cheer");
})();

// --- capture cheer: falling behind then winning it back cheers the swing ------
(() => {
  const s = ctx.ccNewCaptureState();
  const o = { stableMs: 1000, threshold: 2 };
  const step = (mat, t) => ctx.ccCaptureStep(s, mat, t, o);
  step(0, 0);
  step(-3, 100);
  eq(step(-3, 1200), 0, "down a piece: no cheer, baseline lowers");
  step(0, 1300);
  eq(step(0, 2400), 3, "won it back: cheer the +3 swing");
})();

// --- game result parsing (fake DOM) ------------------------------------------
function withDoc({ flipped, text }, fn) {
  const boardEl = { classList: { contains: (c) => c === "flipped" && flipped } };
  const goEl = { textContent: text, offsetParent: {}, getClientRects: () => [1] };
  ctx.document = {
    querySelector: (sel) => {
      if (sel === "wc-chess-board") return boardEl;
      if (sel === ".game-over-modal-content") return goEl;
      return null;
    },
  };
  return fn();
}

eq(withDoc({ flipped: false, text: "White won by checkmate" }, () => ctx.ccReadResult()), "win", "white wins, I'm white");
eq(withDoc({ flipped: true, text: "White won by checkmate" }, () => ctx.ccReadResult()), "loss", "white wins, I'm black");
eq(withDoc({ flipped: false, text: "Black won on time" }, () => ctx.ccReadResult()), "loss", "black wins, I'm white");
eq(withDoc({ flipped: true, text: "Black won on time" }, () => ctx.ccReadResult()), "win", "black wins, I'm black");
eq(withDoc({ flipped: false, text: "Game drawn by repetition" }, () => ctx.ccReadResult()), "draw", "draw");

console.log(`All extension tests passed (${passed} assertions).`);
