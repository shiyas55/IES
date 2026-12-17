const API_ROOT = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const API_BASE = `${API_ROOT}/api`;
const DEFAULT_TIMEOUT_MS = 25000;
const TOKEN_COOKIE = "ies_auth_token";
const USER_KEY = "ies_auth_user";

function readCookie(name) {
  try {
    const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[1]) : "";
  } catch {
    return "";
  }
}

export function getStoredToken() {
  try {
    const ls = localStorage.getItem("ies_auth_token") || "";
    if (ls) return ls;
    const ck = readCookie(TOKEN_COOKIE);
    if (ck) {
      localStorage.setItem("ies_auth_token", ck);
      return ck;
    }
    return "";
  } catch {
    return readCookie(TOKEN_COOKIE);
  }
}

export function setStoredToken(token) {
  try {
    if (token) {
      localStorage.setItem("ies_auth_token", token);
      document.cookie = `${TOKEN_COOKIE}=${encodeURIComponent(token)}; path=/; max-age=315360000; Expires=Fri, 31 Dec 2038 23:59:59 GMT; SameSite=Lax`;
    } else {
      localStorage.removeItem("ies_auth_token");
      localStorage.removeItem(USER_KEY);
      document.cookie = `${TOKEN_COOKIE}=; path=/; max-age=0; SameSite=Lax`;
    }
  } catch {
    // ignore
  }
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem(USER_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setStoredUser(user) {
  try {
    if (user) {
      localStorage.setItem(USER_KEY, JSON.stringify(user));
    } else {
      localStorage.removeItem(USER_KEY);
    }
  } catch {
    // ignore
  }
}

export function saveOfflineCache(key, data) {
  try {
    localStorage.setItem(
      `ies_cache_${key}`,
      JSON.stringify({ savedAt: new Date().toISOString(), data })
    );
  } catch {
    // ignore storage quota errors
  }
}

export function loadOfflineCache(key) {
  try {
    const raw = localStorage.getItem(`ies_cache_${key}`);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export async function apiRequest(path, options = {}) {
  const token = getStoredToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers["Authorization"] = `Token ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }

  const timeoutMs = options.timeoutMs || DEFAULT_TIMEOUT_MS;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      signal: options.signal || controller.signal,
    });
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error("Request timed out while waiting for server response.");
    }
    throw new Error(
      navigator.onLine === false
        ? "Offline: No network connection."
        : err.message || "Network request failed."
    );
  } finally {
    clearTimeout(timer);
  }

  if (response.status === 401) {
    setStoredToken("");
    window.dispatchEvent(new Event("ies:unauthorized"));
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errData = await response.json();
      detail = errData.detail || JSON.stringify(errData);
    } catch {
      // keep default detail
    }
    throw new Error(detail);
  }

  if (options.rawResponse) {
    return response;
  }
  return response.json();
}

export async function downloadAuthorizedFile(path, fallbackFilename = "download.xlsx", options = {}) {
  const resp = await apiRequest(path, { ...options, rawResponse: true, timeoutMs: 45000 });
  const blob = await resp.blob();
  const disposition = resp.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="([^"]+)"/);
  const filename = match ? match[1] : fallbackFilename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.style.display = "none";
  a.href = url;
  a.download = filename;
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  // Delay cleanup so mobile Chrome, Android PWA, and Safari finish reading the blob
  setTimeout(() => {
    a.remove();
    URL.revokeObjectURL(url);
  }, 60000);
  return { blob, filename };
}

export async function downloadReportFile(params, shareOnMobile = false) {
  const qs = new URLSearchParams(params).toString();
  const { blob, filename } = await downloadAuthorizedFile(
    `/reports/export/?${qs}`,
    `attendance_report.${params.format || "xlsx"}`
  );
  if (shareOnMobile && navigator.share && navigator.canShare) {
    try {
      const file = new File([blob], filename, { type: blob.type });
      if (navigator.canShare({ files: [file] })) {
        await navigator.share({ files: [file], title: filename });
      }
    } catch {
      // fallback already downloaded cleanly
    }
  }
}

export function formatMinutes(mins) {
  if (!mins || mins <= 0) return "—";
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  if (h === 0) return `${m}m`;
  return `${h}h ${String(m).padStart(2, "0")}m`;
}

export function formatClockTime(timeStr) {
  if (!timeStr) return "—";
  const cleaned = String(timeStr).replace(/\(.*?\)/g, "").trim();
  if (!cleaned || cleaned === "00:00" || cleaned === "00:00:00" || cleaned === "--") {
    return "—";
  }
  const match = cleaned.match(/^(\d{1,2}):(\d{2})(?::(\d{2}))?$/);
  if (!match) return cleaned;
  let hh = parseInt(match[1], 10);
  const mm = match[2];
  if (Number.isNaN(hh) || hh >= 24) return cleaned;
  const suffix = hh >= 12 ? "PM" : "AM";
  hh = hh % 12 || 12;
  return `${String(hh).padStart(2, "0")}:${mm} ${suffix}`;
}
