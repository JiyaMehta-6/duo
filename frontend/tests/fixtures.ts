import { vi } from "vitest";
import type { DatabaseHealthResponse, HealthResponse } from "../src/types/health";

export const healthFixture: HealthResponse = {
  status: "ok",
  service: "DUO API",
  version: "0.1.0",
  environment: "test",
  timestamp: "2026-12-08T10:00:00Z",
};

export const dbHealthFixture: DatabaseHealthResponse = {
  status: "ok",
  database: "sqlite/duo",
  latency_ms: 0.42,
  timestamp: "2026-12-08T10:00:00Z",
};

/** Stub `fetch` with URL-based responses for the endpoints DUO uses. */
export function stubFetch(
  routes: Record<string, { status?: number; body: unknown }>,
): ReturnType<typeof vi.fn> {
  const mock = vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    const match = Object.entries(routes).find(([path]) => url.endsWith(path));
    if (!match) {
      return Promise.reject(new Error(`Unmocked request: ${url}`));
    }
    const { status = 200, body } = match[1];
    return Promise.resolve(
      new Response(JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    );
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}
