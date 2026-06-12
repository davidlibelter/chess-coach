/*
 * overlay.js — small on-page status box (top-right of the chess.com page).
 *
 * Shows whether the coach backend is connected and your remaining time, with a
 * colour shift as you enter time trouble. This is purely visual feedback; the
 * spoken coaching happens in the Python backend.
 */

window.ccOverlay = (function () {
  let box = null;
  let dot = null;
  let label = null;
  let timeEl = null;

  function fmt(seconds) {
    if (seconds == null) return "--:--";
    const s = Math.max(0, Math.floor(seconds));
    const m = Math.floor(s / 60);
    const rem = s % 60;
    return m + ":" + (rem < 10 ? "0" + rem : rem);
  }

  function ensure() {
    if (box) return;
    box = document.createElement("div");
    box.id = "cc-overlay";

    dot = document.createElement("span");
    dot.className = "cc-dot";

    label = document.createElement("span");
    label.className = "cc-label";
    label.textContent = "Chess Coach";

    timeEl = document.createElement("span");
    timeEl.className = "cc-time";

    box.appendChild(dot);
    box.appendChild(label);
    box.appendChild(timeEl);
    document.body.appendChild(box);
  }

  function update(state) {
    ensure();
    box.style.display = "flex";
    dot.style.background = state.connected ? "#3cc985" : "#d04545";
    label.textContent = state.enabled ? "Chess Coach" : "Coach (paused)";
    timeEl.textContent = fmt(state.myTime);

    const low = state.myTime != null && state.myTime < 30;
    const crit = state.myTime != null && state.myTime < 10;
    box.classList.toggle("cc-lowtime", low && !crit);
    box.classList.toggle("cc-critical", crit);
  }

  function setIdle() {
    if (box) box.style.display = "none";
  }

  return { update, setIdle };
})();
