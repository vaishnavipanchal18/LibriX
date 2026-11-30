/**
 * LibriX Public Frontend Configuration
 * Contains ONLY public API and WebSocket URLs (never credentials or private keys).
 */
export function getApiBaseUrl() {
  if (window.LIBRIX_API_URL) {
    return window.LIBRIX_API_URL.replace(/\/$/, "");
  }
  const { protocol, hostname, port } = window.location;
  // When served via Nginx on port 8080 or directly by FastAPI on 8000-8010, use same-origin
  if (port === "8080" || (Number(port) >= 8000 && Number(port) <= 8010)) {
    return "";
  }
  // Local dev fallback (e.g. python -m http.server on 5500/3000)
  if (hostname === "localhost" || hostname === "127.0.0.1") {
    return `${protocol}//${hostname}:8000`;
  }
  // Vercel production deployment should set window.LIBRIX_API_URL or <meta name="librix-api-url">
  const meta = document.querySelector('meta[name="librix-api-url"]');
  if (meta && meta.content) {
    return meta.content.replace(/\/$/, "");
  }
  return "";
}

export function getWsBaseUrl() {
  const apiBase = getApiBaseUrl();
  if (!apiBase) {
    const wsProto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${wsProto}//${window.location.host}`;
  }
  return apiBase.replace(/^http:/, "ws:").replace(/^https:/, "wss:");
}
