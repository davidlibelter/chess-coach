/*
 * ws_client.js — tiny WebSocket wrapper with auto-reconnect.
 *
 * The backend (python -m backend.live_server) listens on ws://127.0.0.1:8765.
 * The content script may load before the backend is running, so we reconnect
 * with backoff until it appears. Loopback (127.0.0.1) is treated as a secure
 * origin by Chrome, so an https chess.com page is allowed to connect to it.
 */

function ccCreateClient(url, onStatus) {
  let ws = null;
  let connected = false;
  let backoff = 1000;

  function scheduleReconnect() {
    setTimeout(connect, backoff);
    backoff = Math.min(backoff * 1.5, 10000);
  }

  function connect() {
    try {
      ws = new WebSocket(url);
    } catch (e) {
      scheduleReconnect();
      return;
    }
    ws.onopen = () => {
      connected = true;
      backoff = 1000;
      if (onStatus) onStatus(true);
    };
    ws.onclose = () => {
      connected = false;
      if (onStatus) onStatus(false);
      scheduleReconnect();
    };
    ws.onerror = () => {
      try {
        ws.close();
      } catch (e) {
        /* ignore */
      }
    };
  }

  return {
    connect,
    send(obj) {
      if (connected && ws && ws.readyState === 1) {
        try {
          ws.send(JSON.stringify(obj));
        } catch (e) {
          /* ignore transient send errors */
        }
      }
    },
    get connected() {
      return connected;
    },
  };
}
