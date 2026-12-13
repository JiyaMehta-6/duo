import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { isoDaysAgo } from "../src/app/DateRangeProvider";
import { formatMetricValue } from "../src/features/overview/KeyMetrics";
import { seedSession, stubAuthenticated, stubFetch } from "./fixtures";

describe("analytics: global date range", () => {
  it("defaults to the last 90 days and re-requests when the preset changes", async () => {
    const fetchMock = stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    // First load: the backend's default window (last 90 days).
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining(`scorecard?from=${isoDaysAgo(90)}`),
        expect.anything(),
      ),
    );

    // Changing the global selector refetches every analytics consumer.
    await user.selectOptions(screen.getByLabelText("Date range"), "30d");
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining(`scorecard?from=${isoDaysAgo(30)}`),
        expect.anything(),
      ),
    );
  });

  it("switches to explicit date inputs for a custom range", async () => {
    stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    await screen.findByText("Key metrics");
    await user.selectOptions(screen.getByLabelText("Date range"), "custom");

    expect(screen.getByLabelText("From date")).toBeInTheDocument();
    expect(screen.getByLabelText("To date")).toBeInTheDocument();
    const fromInput = screen.getByLabelText("From date") as HTMLInputElement;
    const toInput = screen.getByLabelText("To date") as HTMLInputElement;
    expect(fromInput.max).toBe(toInput.value);
  });
});

describe("analytics: overview scorecard", () => {
  it("renders the workspace's KPI values with unit-aware formatting", async () => {
    stubAuthenticated();
    render(<App />);

    expect(await screen.findByText("Revenue")).toBeInTheDocument();
    // currency: grouped, two decimals at most
    expect(screen.getByText("1,284.5")).toBeInTheDocument();
    // count: whole numbers
    expect(screen.getByText("42")).toBeInTheDocument();
    // ratio change: percentage with a direction arrow
    expect(screen.getByText(/\+16\.8%/)).toBeInTheDocument();
    // a metric with no previous period says so instead of showing 0%
    expect(screen.getByText("Active customers")).toBeInTheDocument();
    expect(screen.getByText("no comparison")).toBeInTheDocument();
  });

  it("requests the scorecard for the selected workspace only", async () => {
    const fetchMock = stubAuthenticated();
    render(<App />);

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/scorecard"),
        expect.anything(),
      ),
    );
    const scorecardCalls = fetchMock.mock.calls.filter(([input]) =>
      String(input).includes("scorecard"),
    );
    expect(scorecardCalls).toHaveLength(1);
    expect(scorecardCalls.every(([input]) => !String(input).includes("/workspaces/2/"))).toBe(true);
  });

  it("surfaces an actionable error when the scorecard cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/scorecard": {
        status: 503,
        body: { detail: "Analytics is warming up" },
      },
    });
    render(<App />);

    // The query retries once (~1s) before the error state appears.
    expect(
      await screen.findByText("Analytics is warming up", {}, { timeout: 8_000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });

  it("shows nothing (not a fake zero) without a workspace", async () => {
    seedSession();
    stubFetch({
      "/api/v1/health": {
        body: {
          status: "ok",
          service: "DUO API",
          version: "0.1.0",
          environment: "test",
          timestamp: "2026-12-08T10:00:00Z",
        },
      },
      "/api/v1/health/db": {
        body: {
          status: "ok",
          database: "sqlite/duo",
          latency_ms: 0.42,
          timestamp: "2026-12-08T10:00:00Z",
        },
      },
      "/api/v1/auth/me": {
        body: {
          id: 1,
          email: "duo@demo.example",
          full_name: "Owner",
          is_active: true,
          created_at: "2026-01-01T00:00:00",
        },
      },
      "/api/v1/workspaces": { body: [] },
    });
    render(<App />);

    expect(await screen.findByText("DUO API")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Key metrics" })).not.toBeInTheDocument();
  });
});

describe("analytics: value formatting", () => {
  it("never renders null as zero and respects each unit", () => {
    expect(formatMetricValue(null, "currency")).toBe("—");
    expect(formatMetricValue(0, "currency")).toBe("0");
    expect(formatMetricValue(1234.5678, "currency")).toBe("1,234.57");
    expect(formatMetricValue(0.1675, "ratio")).toBe("16.8%");
    expect(formatMetricValue(42.4, "count")).toBe("42");
  });

  it("stamps currency values with the workspace's ISO code", () => {
    const expected = new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: "USD",
      maximumFractionDigits: 2,
    }).format(1234.5678);
    expect(formatMetricValue(1234.5678, "currency", "USD")).toBe(expected);
    // Unknown codes fall back to a code prefix rather than crashing.
    expect(formatMetricValue(1234.5678, "currency", "NOT_A_CODE")).toBe("NOT_A_CODE 1,234.57");
    // No profile yet: plain grouped number, never a guessed symbol.
    expect(formatMetricValue(1234.5678, "currency", null)).toBe("1,234.57");
  });
});
