import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { App } from "../src/app/App";
import { dbHealthFixture, healthFixture, stubFetch } from "./fixtures";

describe("overview", () => {
  it("shows live API status from the backend", async () => {
    stubFetch({
      "/api/v1/health": { body: healthFixture },
      "/api/v1/health/db": { body: dbHealthFixture },
    });
    render(<App />);

    expect(await screen.findByText("DUO API")).toBeInTheDocument();
    expect(screen.getByText(/v0\.1\.0 · test/)).toBeInTheDocument();
    expect(screen.getByTestId("status-online")).toBeInTheDocument();
  });

  it("shows database engine and latency reported by the backend", async () => {
    stubFetch({
      "/api/v1/health": { body: healthFixture },
      "/api/v1/health/db": { body: dbHealthFixture },
    });
    render(<App />);

    expect(await screen.findByText("sqlite/duo")).toBeInTheDocument();
    expect(screen.getByText(/0\.42 ms query latency/)).toBeInTheDocument();
  });

  it("shows an error state when the API is unreachable", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => Promise.reject(new TypeError("Failed to fetch"))),
    );
    render(<App />);

    // The health query retries once (~1s) before surfacing the error state.
    // Overview renders three status cards, so several alerts appear at once.
    const alerts = await screen.findAllByRole("alert", {}, { timeout: 8_000 });
    expect(alerts.length).toBeGreaterThan(0);
    expect(screen.getByText("API offline")).toBeInTheDocument();
  });
});
