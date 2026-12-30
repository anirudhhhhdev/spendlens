import { serverAnswered, wakeServer } from "./server";

const TOKEN_KEY = "spendlens.token";

export class ApiError extends Error {
  status: number;
  data: unknown;
  constructor(status: number, message: string, data: unknown = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

export const tokenStore = {
  get: () => {
    try { return localStorage.getItem(TOKEN_KEY); } catch { return null; }
  },
  set: (t: string | null) => {
    try { if (t) localStorage.setItem(TOKEN_KEY, t); else localStorage.removeItem(TOKEN_KEY); } catch { /* ignore */ }
  },
};

function authHeaders(init?: HeadersInit) {
  const headers = new Headers(init);
  const token = tokenStore.get();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  return headers;
}

/** Set by AuthProvider: called when the server says this session is over. */
export const session = { onExpired: () => { /* replaced */ } };

const minutes = (s: number) => (s < 90 ? `${Math.max(1, Math.round(s))} seconds` : `${Math.round(s / 60)} minutes`);

async function toError(res: Response): Promise<ApiError> {
  const data = await res.json().catch(() => ({}));
  const detail = (data as { detail?: unknown }).detail;
  const wait = Number(res.headers.get("Retry-After"));
  const msg = typeof detail === "string" ? detail
    : Array.isArray(detail) ? detail.map((d: { msg?: string; loc?: string[] }) =>
        `${d.loc?.slice(-1)[0] ?? ""}: ${d.msg ?? ""}`.replace(/^: /, "")).join(", ")
    : res.status === 429 ? `Too many requests. Try again in ${wait ? minutes(wait) : "a few minutes"}.`
    : res.status >= 502 && res.status <= 504 ? "The server didn't answer in time. Try again in a moment."
    : `Request failed (${res.status})`;
  if (res.status === 401 && tokenStore.get()) { tokenStore.set(null); session.onExpired(); }
  return new ApiError(res.status, msg, data);
}

/** Vercel answers for a sleeping backend with its own 502-504 page; our API always answers in JSON. */
const fromProxy = (res: Response) =>
  res.status >= 502 && res.status <= 504 && !(res.headers.get("Content-Type") ?? "").includes("json");

/** Repeating these cannot create anything twice. A POST that adds an expense is never repeated by itself. */
const safeToRepeat = (path: string, method = "GET") =>
  method === "GET" || path === "/api/auth/login" || path === "/api/auth/demo";

async function request(path: string, init: RequestInit): Promise<Response> {
  const attempt = async () => {
    const res = await fetch(path, init).catch(() => null);
    if (res && !fromProxy(res)) serverAnswered();
    return res;
  };
  let res = await attempt();
  if ((!res || fromProxy(res)) && navigator.onLine !== false && safeToRepeat(path, init.method) && await wakeServer()) {
    res = await attempt();
  }
  if (!res) {
    throw new ApiError(0, navigator.onLine === false ? "You're offline. Connect to the internet and try again."
      : "Can't reach the server. Try again in a moment.");
  }
  if (!res.ok) throw await toError(res);
  return res;
}

export async function api<T = unknown>(path: string, opts: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, ...init } = opts;
  const headers = authHeaders(init.headers);
  if (json !== undefined) {
    headers.set("Content-Type", "application/json");
    init.body = JSON.stringify(json);
  }
  const res = await request(path, { ...init, headers });
  return (res.status === 204 ? undefined : await res.json()) as T;
}

/** Like `api` for one file, but reports when the upload itself is finished (fetch cannot). */
export function uploadFile<T>(path: string, file: File, onUploaded: () => void): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", path);
    authHeaders().forEach((v, k) => xhr.setRequestHeader(k, v));
    xhr.upload.onload = onUploaded;
    xhr.onerror = () => reject(new ApiError(0, "The upload was interrupted. Check your connection and try again."));
    xhr.onload = () => {
      const headers = new Headers();
      for (const name of ["Content-Type", "Retry-After"]) {
        const v = xhr.getResponseHeader(name);
        if (v) headers.set(name, v);
      }
      const res = new Response(xhr.responseText, { status: xhr.status, headers });
      if (!fromProxy(res)) serverAnswered();
      if (res.ok) res.json().then((d) => resolve(d as T), reject);
      else toError(res).then(reject, reject);
    };
    const body = new FormData();
    body.append("file", file);
    xhr.send(body);
  });
}

/** Authenticated binary fetch (receipt images, CSV). */
export async function apiBlob(path: string): Promise<{ blob: Blob; filename: string | null }> {
  const res = await request(path, { headers: authHeaders() });
  const cd = res.headers.get("Content-Disposition");
  const filename = cd?.match(/filename="?([^";]+)"?/)?.[1] ?? null;
  return { blob: await res.blob(), filename };
}

export async function downloadFile(path: string, fallbackName: string) {
  const { blob, filename } = await apiBlob(path);
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename ?? fallbackName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
