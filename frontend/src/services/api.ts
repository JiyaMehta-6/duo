/**
 * Minimal typed fetch wrapper for the DUO API.
 *
 * - All errors are converted to `ApiError` with a user-safe message.
 * - Never leaks stack traces or raw server internals to the UI.
 */

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

const DEFAULT_TIMEOUT_MS = 15_000;

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);

  try {
    const response = await fetch(path, {
      ...init,
      signal: controller.signal,
      headers: {
        Accept: "application/json",
        ...(init?.headers ?? {}),
      },
    });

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
};
