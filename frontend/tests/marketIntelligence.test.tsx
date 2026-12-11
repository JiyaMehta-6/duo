import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { stubAuthenticated } from "./fixtures";

function openPage(path: string) {
  window.history.pushState({}, "", path);
}

describe("market intelligence", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("separates imported evidence from manual assumptions", async () => {
    stubAuthenticated();
    openPage("/market-intelligence");
    render(<App />);

    expect(await screen.findByText("Evidence")).toBeInTheDocument();
    expect(screen.getByTestId("total-import")).toHaveTextContent("4");
    expect(screen.getByTestId("total-manual")).toHaveTextContent("3");
    expect(screen.getByTestId("total-public_data")).toHaveTextContent("1");
    expect(screen.getByText(/2 products · 2 price points/)).toBeInTheDocument();
    // Every competitor row carries its own source badge (banner + cards).
    expect(screen.getAllByTestId("evidence-import").length).toBeGreaterThan(1);
    expect(screen.getAllByTestId("evidence-manual").length).toBeGreaterThan(1);
  });

  it("renders the pricing and feature matrix per competitor", async () => {
    stubAuthenticated();
    openPage("/market-intelligence");
    render(<App />);

    expect((await screen.findAllByText("Acme Analytics")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("Globex Reports").length).toBeGreaterThan(0);
    expect(screen.getByText("USD 59.00 / monthly")).toBeInTheDocument();
    expect(screen.getByText("no price recorded")).toBeInTheDocument();
    // Feature matrix: present features are chips, absent ones struck through.
    const sso = screen.getAllByTestId("feature-sso");
    expect(sso.length).toBe(2);
    expect(screen.getAllByTestId("feature-audit_logs").length).toBe(2);
    const reviewBlocks = screen.getAllByTestId("product-reviews");
    expect(reviewBlocks[0]).toHaveTextContent("2 reviews · avg 0.40");
  });

  it("scores feature gaps by coverage and review demand", async () => {
    stubAuthenticated();
    openPage("/market-intelligence");
    render(<App />);

    const table = await screen.findByTestId("gap-table");
    expect(table).toBeInTheDocument();
    expect(screen.getAllByText(/dashboards/).length).toBeGreaterThan(0);
    expect(screen.getByText("planned")).toBeInTheDocument();
    expect(screen.getByText("missing")).toBeInTheDocument(); // audit_logs: no feature row
    expect(screen.getByText("70")).toBeInTheDocument(); // opportunity 0.7
    expect(screen.getByText("30")).toBeInTheDocument(); // opportunity 0.3
    expect(screen.getByText(/Acme Analytics, Globex Reports/)).toBeInTheDocument();
  });

  it("shows locally computed sentiment with themes and recent reviews", async () => {
    stubAuthenticated();
    openPage("/market-intelligence");
    render(<App />);

    expect(await screen.findByText(/analysed locally/)).toBeInTheDocument();
    expect(screen.getByTestId("stat-reviews")).toHaveTextContent("4");
    expect(screen.getByTestId("stat-avg-score")).toHaveTextContent("0.25");
    expect(screen.getByTestId("theme-list")).toBeInTheDocument();
    expect(screen.getByText(/Great dashboards/)).toBeInTheDocument();
    expect(screen.getAllByText("negative").length).toBeGreaterThan(0);
    expect(screen.getByText(/nothing leaves this machine/)).toBeInTheDocument();
  });

  it("analyses a new review through the local scorer", async () => {
    stubAuthenticated();
    openPage("/market-intelligence");
    render(<App />);
    const user = userEvent.setup();

    const box = await screen.findByLabelText("Review text");
    await user.type(box, "Excellent value and very intuitive");
    await user.click(screen.getByRole("button", { name: /Analyse & store/ }));

    expect(await screen.findByTestId("review-saved")).toHaveTextContent("Stored: positive (1.00)");
  });

  it("surfaces an actionable error when the report cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/competitors": {
        status: 500,
        body: { detail: "Competitors unavailable" },
      },
    });
    openPage("/market-intelligence");
    render(<App />);

    expect(
      await screen.findByText("Competitors unavailable", {}, { timeout: 8_000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
