import type { components } from "./api-types";

export type Schemas = components["schemas"];
export type Kpi = Schemas["Kpi"];
export type UserPublic = Schemas["UserPublic"];

export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://127.0.0.1:8000/api/v1"
).replace(/\/$/, "");

export const TOKEN_KEY = "scic.token";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public details: unknown = null,
    public requestId: string | null = null,
  ) {
    super(message);
  }
}

export type Query = Record<string, string | number | boolean | null | undefined>;

export function buildUrl(path: string, query?: Query): string {
  const url = new URL(API_BASE_URL + path);
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v === null || v === undefined || v === "") continue;
    url.searchParams.set(k, String(v));
  }
  return url.toString();
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_KEY);
}

export function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

export async function toApiError(res: Response): Promise<ApiError> {
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON error body */
  }
  const err = (body as { error?: Record<string, unknown> } | null)?.error;
  if (err) {
    return new ApiError(
      res.status,
      String(err.code ?? "ERROR"),
      String(err.message ?? res.statusText),
      err.details ?? null,
      (err.request_id as string | undefined) ?? null,
    );
  }
  return new ApiError(res.status, "HTTP_ERROR", res.statusText || `HTTP ${res.status}`);
}

function handleUnauthorized(status: number, path: string) {
  if (status === 401 && typeof window !== "undefined" && path !== "/auth/login") {
    window.sessionStorage.removeItem(TOKEN_KEY);
    if (!window.location.pathname.startsWith("/login")) {
      const next = encodeURIComponent(window.location.pathname + window.location.search);
      // Hard redirect on purpose: clears all in-memory state after the session expired.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.assign(`/login?next=${next}`);
    }
  }
}

export interface FetchOptions {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  query?: Query;
  body?: unknown;
  signal?: AbortSignal;
}

async function rawFetch(path: string, opts: FetchOptions): Promise<Response> {
  let res: Response;
  try {
    res = await fetch(buildUrl(path, opts.query), {
      method: opts.method ?? "GET",
      headers: {
        ...authHeaders(),
        ...(opts.body !== undefined ? { "Content-Type": "application/json" } : {}),
      },
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      signal: opts.signal,
    });
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new ApiError(0, "NETWORK_ERROR", "Tidak dapat terhubung ke API backend.");
  }
  if (!res.ok) {
    handleUnauthorized(res.status, path);
    throw await toApiError(res);
  }
  return res;
}

export async function apiFetch<T>(path: string, opts: FetchOptions = {}): Promise<T> {
  const res = await rawFetch(path, opts);
  return (await res.json()) as T;
}

export async function apiFetchText(path: string, opts: FetchOptions = {}): Promise<string> {
  const res = await rawFetch(path, opts);
  return res.text();
}

export interface BlobResponse {
  blob: Blob;
  filename: string | null;
  headers: Headers;
}

export function parseContentDispositionFilename(header: string | null): string | null {
  if (!header) return null;
  const extMatch = /filename\*\s*=\s*(?:UTF-8'')?([^;]+)/i.exec(header);
  let raw: string | null = null;
  if (extMatch?.[1]) {
    const candidate = extMatch[1].trim().replace(/^["']|["']$/g, "");
    try {
      raw = decodeURIComponent(candidate);
    } catch {
      raw = candidate;
    }
  } else {
    const match = /filename\s*=\s*(?:"([^"]+)"|'([^']+)'|([^;\s]+))/i.exec(header);
    raw = match?.[1] ?? match?.[2] ?? match?.[3] ?? null;
  }
  if (!raw) return null;
  const clean = raw.replace(/^.*[/\\]/, "").trim();
  return clean || null;
}

export async function apiFetchBlob(path: string, opts: FetchOptions = {}): Promise<BlobResponse> {
  const res = await rawFetch(path, opts);
  return {
    blob: await res.blob(),
    filename: parseContentDispositionFilename(res.headers.get("content-disposition")),
    headers: res.headers,
  };
}
