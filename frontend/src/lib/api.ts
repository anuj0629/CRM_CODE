/**
 * Thin typed client for the StoreLink CRM API (/api/v1).
 * - Sends the session cookie (same-origin) and the CSRF header the backend requires on mutations.
 * - Normalises every failure into ApiError using the backend's {error: {code, message, details}} shape.
 */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId?: string;

  constructor(status: number, code: string, message: string, details?: unknown, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

type Params = Record<string, string | number | boolean | null | undefined>;

let onUnauthorized: (() => void) | null = null;
export function setUnauthorizedHandler(handler: (() => void) | null): void {
  onUnauthorized = handler;
}

function buildUrl(path: string, params?: Params): string {
  const url = new URL(`/api/v1${path}`, window.location.origin);
  for (const [key, value] of Object.entries(params ?? {})) {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
  }
  return url.toString();
}

async function request<T>(method: string, path: string, body?: unknown, params?: Params): Promise<T> {
  let response: Response;
  try {
    response = await fetch(buildUrl(path, params), {
      method,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Requested-With": "StoreLinkCRM" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "network_error", "Cannot reach the server. Is the backend running?");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const err = data?.error ?? {};
    if (response.status === 401 && path !== "/auth/login") onUnauthorized?.();
    throw new ApiError(
      response.status,
      err.code ?? `http_${response.status}`,
      err.message ?? `Request failed (${response.status})`,
      err.details,
      err.request_id,
    );
  }
  return data as T;
}

export const api = {
  get: <T>(path: string, params?: Params) => request<T>("GET", path, undefined, params),
  post: <T>(path: string, body?: unknown, params?: Params) => request<T>("POST", path, body ?? {}, params),
  patch: <T>(path: string, body: unknown) => request<T>("PATCH", path, body),
  del: <T>(path: string) => request<T>("DELETE", path),
};

/** Human-friendly message for toasts; includes field details for validation errors. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === "validation_error" && Array.isArray(error.details) && error.details.length) {
      const first = error.details[0] as { field?: string; message?: string };
      return `${first.field ? `${first.field}: ` : ""}${first.message ?? error.message}`;
    }
    return error.message;
  }
  return error instanceof Error ? error.message : "Something went wrong.";
}
