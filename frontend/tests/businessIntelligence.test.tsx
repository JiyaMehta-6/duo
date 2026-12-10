import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/app/App";
import {
  b2bPnlFixture,
  b2bScorecardFixture,
  b2bTrendFixture,
  mrrAccountFixture,
  seedSession,
  stubAuthenticated,
  workspacesFixture,
} from "./fixtures";

function openBiPage() {
  window.history.pushState({}, "", "/business-intelligence");
}

describe("business intelligence (B2C)", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders the P&L statement with previous-period comparison", async () => {
    stubAuthenticated();
    openBiPage();
    render(<App />);

    expect(await screen.findByText("Profit & loss")).toBeInTheDocument();
    // Waiting for a statement-only line guarantees the table has rendered.
    expect(await screen.findByText("Cost of goods sold")).toBeInTheDocument();
    // Revenue value appears in both the KPI strip and the statement.
    expect((await screen.findAllByText("1,284.5")).length).toBeGreaterThan(0);
    expect(screen.getByText("1,100.25")).toBeInTheDocument();
    expect(screen.getAllByText("+16.8%").length).toBeGreaterThan(0);
    // Derived lines keep their own units.
    expect(screen.getByText("64.0%")).toBeInTheDocument(); // margin rate as ratio
    expect(screen.getByText("Net revenue")).toBeInTheDocument();
  });

  it("shows the trend total and the channel breakdown chart", async () => {
    stubAuthenticated();
    openBiPage();
    render(<App />);

    expect(await screen.findByText(/total 1,284\.5/)).toBeInTheDocument();
    expect(await screen.findByTestId("trend-chart")).toBeInTheDocument();
    expect(screen.getByText("Revenue by channel")).toBeInTheDocument();
    expect(await screen.findByTestId("breakdown-chart")).toBeInTheDocument();
  });

  it("lists top products with their revenue share", async () => {
    stubAuthenticated();
    openBiPage();
    render(<App />);

    expect(await screen.findByText("Widget")).toBeInTheDocument();
    expect(screen.getByText("Gadget")).toBeInTheDocument();
    expect(screen.getByText("320")).toBeInTheDocument();
    expect(screen.getByText("50.0%")).toBeInTheDocument();
    expect(screen.getByText("Top products by revenue")).toBeInTheDocument();
  });

  it("exports the P&L as CSV reflecting the active range", async () => {
    const fetchMock = stubAuthenticated();
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => undefined);
    // jsdom has no object-URL API; provide just those two methods.
    const originalCreate = URL.createObjectURL;
    const originalRevoke = URL.revokeObjectURL;
    URL.createObjectURL = vi.fn(() => "blob:duo");
    URL.revokeObjectURL = vi.fn();
    openBiPage();
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("button", { name: /Export P&L CSV/ }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("analytics/export?from="),
        expect.anything(),
      ),
    );
    const exportCall = fetchMock.mock.calls.find(([input]) =>
      String(input).includes("analytics/export"),
    );
    expect(String(exportCall?.[0])).toContain("report=pnl");
    clickSpy.mockRestore();
    URL.createObjectURL = originalCreate;
    URL.revokeObjectURL = originalRevoke;
  });

  it("surfaces an actionable error when the statement cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/pnl": { status: 500, body: { detail: "Statement unavailable" } },
    });
    openBiPage();
    render(<App />);

    expect(
      await screen.findByText("Statement unavailable", {}, { timeout: 8_000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});

describe("business intelligence (B2B)", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows the MRR waterfall and account concentration for a B2B workspace", async () => {
    seedSession();
    window.localStorage.setItem("duo.workspaceId", "2");
    stubAuthenticated({
      "/api/v1/workspaces/2/pnl": { body: b2bPnlFixture },
      "/api/v1/workspaces/2/mrr-by-account": { body: mrrAccountFixture },
      "/api/v1/workspaces/2/scorecard": { body: b2bScorecardFixture },
      "/api/v1/workspaces/2/metrics/mrr/series": { body: b2bTrendFixture },
    });
    openBiPage();
    render(<App />);

    expect(await screen.findByText("MRR waterfall")).toBeInTheDocument();
    expect(await screen.findByText("Ending MRR")).toBeInTheDocument();
    expect(screen.getAllByText("4,500").length).toBeGreaterThan(0);
    expect(screen.getAllByText("54,000").length).toBeGreaterThan(0); // ARR row
    expect(screen.getByText("MRR concentration by account")).toBeInTheDocument();
    expect(await screen.findByText("Acme GmbH")).toBeInTheDocument();
    expect(screen.getByText(/MRR trend/)).toBeInTheDocument();
    // B2C-only affordances are absent, not disabled-and-lying.
    expect(screen.queryByText("Top products by revenue")).not.toBeInTheDocument();
    expect(workspacesFixture[1].business_model).toBe("b2b");
  });
});
