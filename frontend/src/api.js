// Thin fetch wrapper around the OmniTourism REST API (/api/v1).
// - Attaches the JWT access token
// - Refreshes it once on 401 and retries
// - Normalises errors to { message, fields, status, code }

const BASE = (import.meta.env?.VITE_API_BASE || "") + "/api/v1";
const KEY = "omnitourism.auth";

export const session = {
  get() {
    try {
      return JSON.parse(localStorage.getItem(KEY)) || null;
    } catch {
      return null;
    }
  },
  set(value) {
    if (value) localStorage.setItem(KEY, JSON.stringify(value));
    else localStorage.removeItem(KEY);
  },
};

export class ApiError extends Error {
  constructor({ message, fields = {}, status = 0, code = "error" }) {
    super(message);
    this.fields = fields;
    this.status = status;
    this.code = code;
  }
}

let refreshing = null;
async function refreshAccess() {
  const s = session.get();
  if (!s?.refresh) throw new ApiError({ message: "Session expired. Please sign in again.", status: 401 });
  refreshing ??= fetch(`${BASE}/auth/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: s.refresh }),
  })
    .then(async (r) => {
      if (!r.ok) throw new ApiError({ message: "Session expired. Please sign in again.", status: 401 });
      const data = await r.json();
      session.set({ ...s, access: data.access, refresh: data.refresh || s.refresh });
    })
    .finally(() => (refreshing = null));
  return refreshing;
}

function toQuery(params) {
  if (!params) return "";
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") q.append(k, v);
  });
  const s = q.toString();
  return s ? `?${s}` : "";
}

export async function request(method, path, { body, params, retry = true } = {}) {
  const s = session.get();
  const headers = {};
  const isForm = typeof FormData !== "undefined" && body instanceof FormData;
  if (body !== undefined && !isForm) headers["Content-Type"] = "application/json";
  if (s?.access) headers.Authorization = `Bearer ${s.access}`;
  let res;
  try {
    res = await fetch(`${BASE}${path}${toQuery(params)}`, {
      method,
      headers,
      body: body === undefined ? undefined : isForm ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError({ message: "Cannot reach the server. Check your connection and try again.", status: 0 });
  }
  if (res.status === 401 && retry && s?.refresh && !path.startsWith("/auth/")) {
    try {
      await refreshAccess();
    } catch (e) {
      session.set(null);
      window.dispatchEvent(new Event("omni:logout"));
      throw e;
    }
    return request(method, path, { body, params, retry: false });
  }
  if (res.status === 204 || res.status === 205) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok && res.status !== 402) {
    const err = data?.error || {};
    throw new ApiError({
      message: err.message || data?.detail || `Request failed (${res.status}).`,
      fields: err.fields || {},
      status: res.status,
      code: err.code,
    });
  }
  return data;
}

export const api = {
  get: (p, params) => request("GET", p, { params }),
  post: (p, body) => request("POST", p, { body: body ?? {} }),
  patch: (p, body) => request("PATCH", p, { body }),
  del: (p) => request("DELETE", p),
  list: (p, params) => request("GET", p, { params: { page_size: 100, ...params } }).then((d) => d.results ?? d),
};

export async function login(username, password) {
  const data = await request("POST", "/auth/login/", { body: { username, password }, retry: false });
  session.set({ access: data.access, refresh: data.refresh, user: data.user });
  return data.user;
}

export async function logout() {
  const s = session.get();
  try {
    if (s?.refresh) await request("POST", "/auth/logout/", { body: { refresh: s.refresh }, retry: false });
  } finally {
    session.set(null);
  }
}

export const money = (v) =>
  v === null || v === undefined || v === ""
    ? "—"
    : Number(v).toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 2 });

export const date = (v, opts = { day: "numeric", month: "short", year: "numeric" }) =>
  v ? new Date(v.length === 10 ? `${v}T00:00:00` : v).toLocaleDateString("en-GB", opts) : "—";

export const dateTime = (v) =>
  v ? new Date(v).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "—";
