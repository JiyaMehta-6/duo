import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import {
  accountHealthFixture,
  seedSession,
  stubAuthenticated,
  workspacesFixture,
} from "./fixtures";

function openPage(path: string) {
  window.history.pushState({}, "", path);
}

describe("customer intelligence (B2C)", () => {
  it("renders historical value with the honest CAC gap", async () => {
    stubAuthenticated();
    openPage("/customer-intelligence");
    render(<App />);

    expect(await screen.findByText("Paying customers")).toBeInTheDocument();
    expect(await screen.findByText("213.33")).toBeInTheDocument(); // revenue / customer
    expect(screen.getByText("66.7%")).toBeInTheDocument(); // repeat rate as ratio
    expect(screen.getByText("12.5 d")).toBeInTheDocument(); // avg lifespan
    expect(screen.getByText("Not tracked")).toBeInTheDocument(); // CAC is never invented
    expect(screen.getByText(/marketing spend/)).toBeInTheDocument();
  });

  it("shows the RFM segment chart and the scored buyer table", async () => {
    stubAuthenticated();
    openPage("/customer-intelligence");
    render(<App />);

    expect(await screen.findByTestId("rfm-chart")).toBeInTheDocument();
    expect(await screen.findByText("alice@example.com")).toBeInTheDocument();
    expect(screen.getByText("555")).toBeInTheDocument(); // RFM score column
    expect(screen.getByText("champions")).toBeInTheDocument(); // segment badge
    expect(screen.getByText("95d")).toBeInTheDocument(); // recency in days
    expect(screen.getByText(/3 buyers/)).toBeInTheDocument();
  });

  it("renders the cohort retention heatmap", async () => {
    stubAuthenticated();
    openPage("/customer-intelligence");
    render(<App />);

    const table = await screen.findByTestId("cohort-table");
    expect(table).toBeInTheDocument();
    expect(screen.getByText("2025-12")).toBeInTheDocument();
    expect(screen.getByText("50%")).toBeInTheDocument(); // December cohort, month 1
    expect(screen.getAllByText("100%").length).toBeGreaterThan(0);
    expect(screen.getByTitle("1 of 2 active")).toBeInTheDocument();
  });

  it("surfaces an actionable error when the report cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/customer-value": {
        status: 500,
        body: { detail: "Value unavailable" },
      },
    });
    openPage("/customer-intelligence");
    render(<App />);

    expect(
      await screen.findByText("Value unavailable", {}, { timeout: 8_000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("customer intelligence (B2B)", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows account health with renewal and churn labels", async () => {
    seedSession();
    window.localStorage.setItem("duo.workspaceId", "2");
    stubAuthenticated({
      "/api/v1/workspaces/2/account-health": { body: accountHealthFixture },
    });
    openPage("/customer-intelligence");
    render(<App />);

    expect(await screen.findByText("Renewer Co")).toBeInTheDocument();
    expect(screen.getByText("renewal due")).toBeInTheDocument();
    expect(screen.getByText("churned")).toBeInTheDocument();
    expect(screen.getByText("Acme GmbH")).toBeInTheDocument();
    expect(screen.getByText("2026-12-31")).toBeInTheDocument(); // renewal date
    expect(screen.getByText(/total MRR 700/)).toBeInTheDocument();
    // B2C-only sections are absent, not empty placeholders.
    expect(screen.queryByText("RFM segments")).not.toBeInTheDocument();
    expect(screen.queryByText("Cohort retention")).not.toBeInTheDocument();
    expect(workspacesFixture[1].business_model).toBe("b2b");
  });
});
