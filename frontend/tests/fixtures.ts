import { vi } from "vitest";
import { setToken } from "../src/services/api";
import type { DatabaseHealthResponse, HealthResponse } from "../src/types/health";
import type { BusinessProfile, Member, User, WorkspaceWithRole } from "../src/types/auth";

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

export const userFixture: User = {
  id: 1,
  email: "duo@demo.example",
  full_name: "DUO Demo Owner",
  is_active: true,
  created_at: "2026-01-01T00:00:00",
};

export const workspacesFixture: WorkspaceWithRole[] = [
  {
    id: 1,
    name: "Northwind Goods",
    business_model: "b2c",
    slug: "northwind-goods",
    description: "Synthetic D2C store.",
    is_demo: true,
    created_at: "2026-01-01T00:00:00",
    role: "owner",
  },
  {
    id: 2,
    name: "Helios Analytics",
    business_model: "b2b",
    slug: "helios-analytics",
    description: "Synthetic SaaS company.",
    is_demo: true,
    created_at: "2026-01-02T00:00:00",
    role: "owner",
  },
];

/** Same workspaces, but the signed-in user is only a read-only viewer. */
export const viewerWorkspacesFixture: WorkspaceWithRole[] = workspacesFixture.map((workspace) => ({
  ...workspace,
  role: "viewer" as const,
}));

export const membersFixture: Member[] = [
  {
    id: 10,
    user_id: 1,
    role: "owner",
    created_at: "2026-01-01T00:00:00",
    email: "duo@demo.example",
    full_name: "DUO Demo Owner",
  },
  {
    id: 11,
    user_id: 2,
    role: "analyst",
    created_at: "2026-02-01T00:00:00",
    email: "analyst@demo.example",
    full_name: "DUO Demo Analyst",
  },
];

export const profileFixture: BusinessProfile = {
  id: 1,
  workspace_id: 1,
  legal_name: "Northwind Goods LLC",
  industry: "E-commerce / Retail",
  website: "https://northwind-goods.example",
  currency: "USD",
  timezone: "America/New_York",
  country: "US",
  founded_year: 2019,
  config: { target_repeat_rate: 0.35 },
};

type Route = { status?: number; body: unknown };

/**
 * Stub `fetch` with URL-based responses for the endpoints DUO uses.
 *
 * Route keys may be prefixed with an HTTP method (`"POST /api/v1/workspaces"`)
 * to answer only that verb; unprefixed keys match any method.
 */
export function stubFetch(routes: Record<string, Route>): ReturnType<typeof vi.fn> {
  const mock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();

    const entries = Object.entries(routes);
    const match =
      entries.find(([key]) => {
        const [verb, path] = key.includes(" ") ? key.split(" ") : ["", key];
        return verb === method && url.endsWith(path);
      }) ??
      entries.find(([key]) => {
        const [verb, path] = key.includes(" ") ? key.split(" ") : ["", key];
        return verb === "" && url.endsWith(path);
      });

    if (!match) {
      return Promise.reject(new Error(`Unmocked request: ${method} ${url}`));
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

/** Endpoints every authenticated screen needs. */
export function authenticatedRoutes(): Record<string, Route> {
  return {
    "/api/v1/health": { body: healthFixture },
    "/api/v1/health/db": { body: dbHealthFixture },
    "/api/v1/auth/me": { body: userFixture },
    "/api/v1/workspaces": { body: workspacesFixture },
  };
}

/** Persist a session token so the app boots as a signed-in user. */
export function seedSession(token = "test-access-token"): void {
  setToken(token);
}

/** Boot the app signed in, with health + workspace endpoints stubbed. */
export function stubAuthenticated(overrides: Record<string, Route> = {}) {
  seedSession();
  return stubFetch({ ...authenticatedRoutes(), ...overrides });
}
