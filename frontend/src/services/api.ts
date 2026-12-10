/**
 * Minimal typed fetch wrapper for the DUO API.
 *
 * - Attaches the session token when present.
 * - All errors become `ApiError` with a user-safe message.
 * - Never leaks stack traces or raw server internals to the UI.
 * - A 401 clears the session and emits `duo:unauthorized` so the app can
 *   route to the login screen.
 */

const TOKEN_KEY = "duo.token";

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}

const DEFAULT_TIMEOUT_MS = 15_000;

async function request<T>(path: string, init?: RequestInit, asText = false): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);
  const token = getToken();
  // FormData bodies must keep the browser-generated multipart boundary, so the
  // JSON content type is only applied to explicit (stringified) bodies.
  const isFormData = init?.body instanceof FormData;

  try {
    const response = await fetch(path, {
      ...init,
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...(init?.body && !isFormData ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });

    if (response.status === 401) {
      clearToken();
      window.dispatchEvent(new CustomEvent("duo:unauthorized"));
    }

    if (!response.ok) {
      let detail = `Request failed (${response.status})`;
      try {
        const body = (await response.json()) as { detail?: string };
        if (body.detail) detail = body.detail;
      } catch {
        // Non-JSON error body: keep the generic message.
      }
      throw new ApiError(detail, response.status);
    }

    if (response.status === 204) {
      return undefined as T;
    }
    // CSV exports (and any other non-JSON payload) are returned verbatim.
    if (asText) {
      return (await response.text()) as T;
    }
    return (await response.json()) as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("The request timed out. Is the backend running?", 408);
    }
    throw new ApiError("Cannot reach the DUO API. Is the backend running?", 0);
  } finally {
    window.clearTimeout(timeout);
  }
}

export const api = {
  get: <T>(path: string): Promise<T> => request<T>(path),
  post: <T>(path: string, body?: unknown): Promise<T> =>
    request<T>(path, {
      method: "POST",
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  patch: <T>(path: string, body: unknown): Promise<T> =>
    request<T>(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: <T>(path: string): Promise<T> => request<T>(path, { method: "DELETE" }),
  /** Multipart upload: sends `FormData` without a JSON content type. */
  upload: <T>(path: string, form: FormData): Promise<T> =>
    request<T>(path, { method: "POST", body: form }),
  /** Raw body (CSV export downloads). */
  text: (path: string): Promise<string> => request<string>(path, undefined, true),
};
