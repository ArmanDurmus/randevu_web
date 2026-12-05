// Shared helpers for talking to the backend and formatting its data.
// Booking times from the API are naive clinic-local datetimes ("2026-12-07T10:00:00"),
// so they are formatted by string, never through Date (which would apply the
// browser's own timezone).

export const API_BASE = window.API_BASE ?? "http://localhost:8000";
const TOKEN_KEY = "access_token";

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export function getToken() {
  try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
}

export function clearToken() {
  try { localStorage.removeItem(TOKEN_KEY); } catch { /* storage unavailable */ }
}

export function setToken(token) {
  try { localStorage.setItem(TOKEN_KEY, token); } catch { /* storage unavailable */ }
}

export function redirectToLogin() {
  location.href = `/login?next=${encodeURIComponent(location.pathname)}`;
}

export function logout() {
  clearToken();
  location.href = "/login";
}

function errorMessage(data) {
  const detail = data?.detail;
  if (typeof detail === "string") return detail;
  // 422 validation errors: our own validators raise Turkish messages ("Value error, ...").
  const custom = Array.isArray(detail) && detail.find((d) => d.msg?.startsWith("Value error, "));
  if (custom) return custom.msg.slice("Value error, ".length);
  if (Array.isArray(detail)) return "Girilen bilgiler geçersiz. Lütfen kontrol edip tekrar deneyin.";
  return "Beklenmeyen bir hata oluştu. Lütfen tekrar deneyin.";
}

/**
 * fetch() wrapper. Throws ApiError with a user-readable message on failure.
 * auth: true sends the stored admin/staff token; a 401 sends the user to /login.
 */
export async function apiFetch(path, { method = "GET", body, form, auth = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  // form: send as application/x-www-form-urlencoded (what /auth/token expects)
  if (form !== undefined) body = new URLSearchParams(form);
  if (auth) {
    const token = getToken();
    if (!token) {
      redirectToLogin();
      throw new ApiError(401, "Giriş yapmanız gerekiyor.");
    }
    headers.Authorization = `Bearer ${token}`;
  }

  let res;
  try {
    res = await fetch(API_BASE + path, {
      method,
      headers,
      body: body === undefined || body instanceof URLSearchParams ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol edin.");
  }

  if (auth && res.status === 401) {
    clearToken();
    redirectToLogin();
    throw new ApiError(401, "Oturumunuzun süresi doldu. Lütfen tekrar giriş yapın.");
  }
  if (res.status === 204) return null;

  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, errorMessage(data));
  return data;
}

// ---------- formatting ----------

export function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

/** "2026-12-07T10:00:00" -> "07.12.2026" */
export function formatDate(iso) {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}.${m}.${y}`;
}

/** "2026-12-07T10:00:00" -> "10:00" */
export function formatTime(iso) {
  return iso.slice(11, 16);
}

export function formatDateTime(iso) {
  return `${formatDate(iso)} ${formatTime(iso)}`;
}

/** Local date as "YYYY-MM-DD" (for <input type="date"> and API params). */
export function toISODate(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** Current local time in the API's naive format, for comparing with booking times. */
export function nowISO() {
  const now = new Date();
  return `${toISODate(now)}T${now.toTimeString().slice(0, 8)}`;
}

/** Digits and a leading + only, for tel: links. */
export function telHref(phone) {
  return `tel:${String(phone).replace(/[^\d+]/g, "")}`;
}

export const STATUS_LABELS = {
  pending: "Onay bekliyor",
  confirmed: "Onaylandı",
  rejected: "Reddedildi",
  cancelled: "İptal edildi",
};

export const MAX_ADVANCE_DAYS = 14; // mirrors MAX_ADVANCE_BOOKING in booking_service.py
