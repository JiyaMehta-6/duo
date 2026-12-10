import { vi } from "vitest";
import { setToken } from "../src/services/api";
import type { DatabaseHealthResponse, HealthResponse } from "../src/types/health";
import type { BusinessProfile, Member, User, WorkspaceWithRole } from "../src/types/auth";
import type { Scorecard } from "../src/types/analytics";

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

/** Default B2C scorecard for workspace 1 (matches the backend's defaults). */
export const scorecardFixture: Scorecard = {
  range: { from: "2026-09-12", to: "2026-12-10" },
  items: [
    {
      key: "revenue",
      label: "Revenue",
      unit: "currency",
      value: 1284.5,
      previous: 1100.25,
      change: 184.25,
      change_pct: 0.1675,
    },
    {
      key: "orders",
      label: "Orders",
      unit: "count",
      value: 42,
      previous: 40,
      change: 2,
      change_pct: 0.05,
    },
    {
      key: "aov",
      label: "Average order value",
      unit: "currency",
      value: 30.58,
      previous: 27.51,
      change: 3.07,
      change_pct: 0.1116,
    },
    {
      key: "active_customers",
      label: "Active customers",
      unit: "count",
      value: 31,
      previous: null,
      change: null,
      change_pct: null,
    },
  ],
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
    // Analytics endpoints carry query strings (?from=…&to=…); match on the
    // path only so route keys stay stable regardless of parameters.
    const pathOnly = url.split("?")[0];

    const entries = Object.entries(routes);
    const match =
      entries.find(([key]) => {
        const [verb, path] = key.includes(" ") ? key.split(" ") : ["", key];
        return verb === method && pathOnly.endsWith(path);
      }) ??
      entries.find(([key]) => {
        const [verb, path] = key.includes(" ") ? key.split(" ") : ["", key];
        return verb === "" && pathOnly.endsWith(path);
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
    // Overview's KPI strip; workspace 1 is the default (B2C) selection.
    "/api/v1/workspaces/1/scorecard": { body: scorecardFixture },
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
