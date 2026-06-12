/*
 * content.js — orchestrator that runs on chess.com pages.
 *
 * Every poll it reads the live game state, derives a ply counter from board
 * changes, and streams a snapshot to the backend in the exact shape that
 * backend/coaching.py Snapshot.from_dict expects:
 *   { my_turn, my_time, opp_time, ply, move_number, increment, base_time, fen }
 */

const CC_WS_URL = "ws://127.0.0.1:8765";
const CC_POLL_MS = 250;
const CC_DEBUG = false; // set true to log every snapshot in the page console.
// If your clock hasn't changed in this long while it's "your turn", the game
// isn't actually running (game over / not started / viewing) — so don't nag.
const CC_CLOCK_STALE_MS = 2500;
// Material must hold steady this long before we cheer (so we don't fire mid-trade).
const CC_MATERIAL_STABLE_MS = 1200;
// Cheer only when you net at least this much material (2 = the exchange / a swap+pawn).
const CC_CAPTURE_THRESHOLD = 2;

let ccPly = 0;
let ccLastSig = null;
let ccEnabled = true;
let ccLoggedBoard = false;
let ccLastMyTime = null;
let ccLastChangeAt = 0;
let ccGameOverSent = false;
const ccCapture = ccNewCaptureState();

function ccSaveStatus(connected) {
  console.info("[ChessCoach] backend " + (connected ? "connected" : "disconnected"));
  try {
    chrome.storage.local.set({ ccStatus: { connected, at: Date.now() } });
  } catch (e) {
    /* storage may be unavailable in some contexts */
  }
}
const ccClient = ccCreateClient(CC_WS_URL, ccSaveStatus);
ccClient.connect();

// Respect the popup's on/off toggle.
try {
  chrome.storage.local.get(["enabled"], (r) => {
    if (r && r.enabled === false) ccEnabled = false;
  });
  chrome.storage.onChanged.addListener((changes) => {
    if (changes.enabled) ccEnabled = changes.enabled.newValue !== false;
  });
} catch (e) {
  /* ignore */
}

setInterval(() => {
  const st = ccReadGameState();
  if (!st.present || st.myTime == null) {
    window.ccOverlay.setIdle();
    return;
  }

  if (!ccLoggedBoard) {
    ccLoggedBoard = true;
    console.info(
      "[ChessCoach] board detected. myTime=%s oppTime=%s myTurn=%s color=%s material=%s. " +
        "If these look wrong, fix the selectors in selectors.js.",
      st.myTime, st.oppTime, st.myTurn, ccUserColor(), st.material
    );
  }

  // A change in the piece layout means a move was played -> advance the ply.
  if (st.signature && st.signature !== ccLastSig) {
    if (ccLastSig !== null) ccPly++;
    ccLastSig = st.signature;
  }

  // Is the game actually live? A running clock on your move ticks down. If your
  // time hasn't moved for a couple of seconds, or chess.com shows a game-over
  // dialog, treat it as "not your move" so the coach goes quiet.
  const now = Date.now();
  if (st.myTime !== ccLastMyTime) {
    ccLastMyTime = st.myTime;
    ccLastChangeAt = now;
  }
  const clockRunning = now - ccLastChangeAt < CC_CLOCK_STALE_MS;
  const gameOver = ccIsGameOver();
  const effectiveMyTurn = !!st.myTurn && clockRunning && !gameOver;

  // Announce the result once, when the game-over dialog first appears.
  if (gameOver) {
    if (!ccGameOverSent) {
      ccGameOverSent = true;
      const result = ccReadResult();
      console.info("[ChessCoach] game over, result =", result);
      if (ccEnabled && result) ccClient.send({ type: "game_over", result });
    }
  } else {
    ccGameOverSent = false; // reset for the next game
  }

  // Live material cheer (board-only, no engine). Celebrate net material gains once
  // the position settles. Uses only public info you can already see; purely hype.
  const cheer = ccCaptureStep(ccCapture, st.material, now, {
    stableMs: CC_MATERIAL_STABLE_MS,
    threshold: CC_CAPTURE_THRESHOLD,
  });
  if (!gameOver && cheer > 0 && ccEnabled) {
    console.info("[ChessCoach] won material (+%s) — cheering", cheer);
    ccClient.send({ type: "good_capture", amount: cheer });
  }

  if (gameOver) {
    window.ccOverlay.setIdle();
  } else {
    window.ccOverlay.update({
      connected: ccClient.connected,
      myTime: st.myTime,
      myTurn: effectiveMyTurn,
      enabled: ccEnabled,
    });
  }

  // Always send a snapshot: when it's no longer your move, my_turn:false makes the
  // backend's ticker stop nagging (otherwise it keeps going from the last state).
  const snapshot = {
    my_turn: ccEnabled && effectiveMyTurn,
    my_time: st.myTime,
    opp_time: st.oppTime || 0,
    ply: ccPly,
    move_number: Math.ceil(ccPly / 2),
    increment: 0,
    base_time: 0,
    fen: st.fen,
  };
  if (CC_DEBUG) console.debug("[ChessCoach] snapshot", snapshot);
  ccClient.send(snapshot);
}, CC_POLL_MS);
