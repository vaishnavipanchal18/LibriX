/**
 * LibriX API Client, XSS-safe DOM helpers, and Toast notifications
 */
import { getApiBaseUrl } from "./config.js";

let _accessToken = sessionStorage.getItem("librix_session_token") || null;

export function setAccessToken(token) {
  _accessToken = token;
  if (token) {
    sessionStorage.setItem("librix_session_token", token);
  } else {
    sessionStorage.removeItem("librix_session_token");
  }
}

export function getAccessToken() {
  return _accessToken;
}

export function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function showToast(message, type = "info") {
  let container = document.getElementById("lx-toast-container");
  if (!container) {
    container = document.createElement("div");
    container.id = "lx-toast-container";
    container.className = "lx-toast-container";
    document.body.appendChild(container);
  }
  const toast = document.createElement("div");
  toast.className = `lx-toast ${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.remove();
  }, 4200);
}

export async function apiFetch(path, options = {}) {
  const base = getApiBaseUrl();
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (_accessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${_accessToken}`);
  }

  let resp = await fetch(`${base}${path}`, {
    ...options,
    headers,
    credentials: "include",
  });

  if (resp.status === 401 && !options._retried && !path.includes("/api/auth/login") && !path.includes("/api/auth/refresh")) {
    try {
      const refResp = await fetch(`${base}/api/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      if (refResp.ok) {
        const refData = await refResp.json();
        if (refData.access_token) {
          setAccessToken(refData.access_token);
          headers.set("Authorization", `Bearer ${refData.access_token}`);
          resp = await fetch(`${base}${path}`, { ...options, headers, credentials: "include", _retried: true });
        }
      }
    } catch {
      // Ignore refresh network error
    }
  }

  if (!resp.ok) {
    let errMsg = `Request failed (${resp.status})`;
    try {
      const errBody = await resp.json();
      if (errBody.detail) {
        errMsg = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore non-JSON error
    }
    throw new Error(errMsg);
  }

  const ct = resp.headers.get("Content-Type") || "";
  if (ct.includes("application/json")) {
    return resp.json();
  }
  return resp.text();
}
