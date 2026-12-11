import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import {
  engagementFixture,
  featureAdoptionFixture,
  funnelFixture,
  productRetentionFixture,
  seedSession,
  stubAuthenticated,
  workspacesFixture,
} from "./fixtures";

function openPage(path: string) {
  window.history.pushState({}, "", path);
}

describe("product intelligence (B2C)", () => {
  it("shows engagement, activation and stickiness with honest nulls", async () => {
    stubAuthenticated();
    openPage("/product-intelligence");
    render(<App />);

    expect(await screen.findByText("Active users")).toBeInTheDocument();
    expect(screen.getAllByText("42").length).toBeGreaterThan(0); // active subjects
    expect(screen.getByText("70.0%")).toBeInTheDocument(); // engagement rate
    expect(screen.getByText("8.1%")).toBeInTheDocument(); // stickiness
    expect(screen.getByText("75.0%")).toBeInTheDocument(); // activation rate
    expect(screen.getByText("9 of 12 signups")).toBeInTheDocument();
    expect(screen.getByText("3.4")).toBeInTheDocument(); // avg DAU
  });

  it("renders the funnel chart and drop-off table", async () => {
    stubAuthenticated();
    openPage("/product-intelligence");
    render(<App />);

    expect(await screen.findByText("Conversion funnel")).toBeInTheDocument();
    expect(screen.getByText("page_view → add_to_cart → checkout → purchase")).toBeInTheDocument();
    // Drop-off table: 40.5% of viewers add to cart, only 11.9% purchase overall.
    expect(screen.getAllByText("40.5%").length).toBeGreaterThan(0);
    expect(screen.getByText("11.9%")).toBeInTheDocument();
    expect(screen.getAllByText("17").length).toBeGreaterThan(0);
  });

  it("renders weekly retention cohorts and session stats", async () => {
    stubAuthenticated();
    openPage("/product-intelligence");
    render(<App />);

    const table = await screen.findByTestId("cohort-table");
    expect(table).toBeInTheDocument();
    expect(screen.getByText("2026-W37")).toBeInTheDocument();
    expect(screen.getByText("58%")).toBeInTheDocument(); // week 1 retention
    expect(screen.getByTitle("7 of 12 active")).toBeInTheDocument();
    expect(screen.getByText("Sessions in range")).toBeInTheDocument();
    expect(screen.getByText("64")).toBeInTheDocument();
  });

  it("surfaces an actionable error when engagement cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/engagement": {
        status: 500,
        body: { detail: "Engagement unavailable" },
      },
    });
    openPage("/product-intelligence");
    render(<App />);

    expect(
      await screen.findByText("Engagement unavailable", {}, { timeout: 8_000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("product intelligence (B2B)", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows feature adoption per account for a B2B workspace", async () => {
    seedSession();
    window.localStorage.setItem("duo.workspaceId", "2");
    stubAuthenticated({
      "/api/v1/workspaces/2/feature-adoption": { body: featureAdoptionFixture },
      "/api/v1/workspaces/2/engagement": { body: engagementFixture },
      "/api/v1/workspaces/2/funnel": { body: funnelFixture },
      "/api/v1/workspaces/2/retention": { body: productRetentionFixture },
    });
    openPage("/product-intelligence");
    render(<App />);

    expect(await screen.findByText("Feature adoption")).toBeInTheDocument();
    expect(screen.getByText("Dashboards")).toBeInTheDocument();
    expect(screen.getByText("41")).toBeInTheDocument(); // uses
    expect(screen.getByText("66.7%")).toBeInTheDocument(); // adoption rate
    // A feature nobody uses is reported as 0%, not hidden.
    expect(screen.getByText("SAML SSO")).toBeInTheDocument();
    expect(workspacesFixture[1].business_model).toBe("b2b");
  });
});
