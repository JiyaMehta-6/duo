import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { seedSession, stubAuthenticated, stubFetch } from "./fixtures";

describe("overview", () => {
  it("shows live API status from the backend", async () => {
    stubAuthenticated();
    render(<App />);

    expect(await screen.findByText("DUO API")).toBeInTheDocument();
    expect(screen.getByText(/v0\.1\.0 · test/)).toBeInTheDocument();
    expect(screen.getByTestId("status-online")).toBeInTheDocument();
  });

  it("shows database engine and latency reported by the backend", async () => {
    stubAuthenticated();
    render(<App />);

    expect(await screen.findByText("sqlite/duo")).toBeInTheDocument();
    expect(screen.getByText(/0\.42 ms query latency/)).toBeInTheDocument();
  });

  it("shows an error state when the API is unreachable", async () => {
    // Session works, health endpoints do not - the shell must say so honestly.
    seedSession();
    stubFetch({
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

    // The health query retries once (~1s) before surfacing the error state.
    // Overview renders three status cards, so several alerts appear at once.
    const alerts = await screen.findAllByRole("alert", {}, { timeout: 8_000 });
    expect(alerts.length).toBeGreaterThan(0);
    expect(screen.getByText("API offline")).toBeInTheDocument();
  });

  it("does not claim the API is online when health data is missing", async () => {
    stubFetch({
      "/api/v1/health": { status: 503, body: { detail: "starting" } },
      "/api/v1/health/db": { status: 503, body: { detail: "starting" } },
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
    seedSession();
    render(<App />);

    expect(await screen.findByText("API offline", {}, { timeout: 8_000 })).toBeInTheDocument();
    expect(screen.queryByTestId("status-online")).not.toBeInTheDocument();
  });
});
