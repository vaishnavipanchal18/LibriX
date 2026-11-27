/**
 * LibriX WebSocket Client with bounded exponential backoff and polling fallback
 */
import { getWsBaseUrl } from "./config.js";
import { getAccessToken } from "./api.js";

export function connectLiveSocket(path, onMessage, onStatusChange, pollFallbackFn = null) {
  let ws = null;
  let retries = 0;
  let closedManually = false;
  let pollTimer = null;

  function startPollingFallback() {
    if (!pollFallbackFn || pollTimer) return;
    pollTimer = setInterval(pollFallbackFn, 5000);
  }

  function stopPollingFallback() {
    if (pollTimer) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function connect() {
    if (closedManually) return;
    const token = getAccessToken();
    const qs = token ? `?token=${encodeURIComponent(token)}` : "";
    const url = `${getWsBaseUrl()}${path}${qs}`;
    try {
      ws = new WebSocket(url);
    } catch {
      onStatusChange?.("disconnected");
      startPollingFallback();
      return;
    }

    ws.onopen = () => {
      retries = 0;
      stopPollingFallback();
      onStatusChange?.("connected");
    };

    ws.onmessage = (evt) => {
      try {
        const data = JSON.parse(evt.data);
        onMessage(data);
      } catch {
        // ignore invalid frame
      }
    };

    ws.onclose = () => {
      onStatusChange?.("disconnected");
      if (closedManually) return;
      startPollingFallback();
      retries = Math.min(retries + 1, 5);
      const delayMs = Math.min(30000, 1000 * Math.pow(2, retries));
      setTimeout(connect, delayMs);
    };

    ws.onerror = () => {
      ws?.close();
    };
  }

  connect();

  return () => {
    closedManually = true;
    stopPollingFallback();
    ws?.close();
  };
}
