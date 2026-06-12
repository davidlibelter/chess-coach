/* popup.js — shows backend connection status and the coaching on/off toggle. */

const dot = document.getElementById("dot");
const statusText = document.getElementById("statusText");
const enabled = document.getElementById("enabled");

function renderStatus(status) {
  // Treat the saved status as "connected" only if it's recent (content script
  // updates it continuously while a chess.com tab is open).
  const fresh = status && status.at && Date.now() - status.at < 4000;
  const connected = fresh && status.connected;
  dot.classList.toggle("on", !!connected);
  if (!fresh) {
    statusText.textContent = "no chess.com tab";
  } else {
    statusText.textContent = connected ? "connected" : "not running";
  }
}

chrome.storage.local.get(["ccStatus", "enabled"], (r) => {
  renderStatus(r.ccStatus);
  enabled.checked = r.enabled !== false;
});

chrome.storage.onChanged.addListener((changes) => {
  if (changes.ccStatus) renderStatus(changes.ccStatus.newValue);
});

enabled.addEventListener("change", () => {
  chrome.storage.local.set({ enabled: enabled.checked });
});
