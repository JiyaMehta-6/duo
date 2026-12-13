import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { stubAuthenticated } from "./fixtures";

function openPage(path: string) {
  window.history.pushState({}, "", path);
}

describe("predictive intelligence", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows the fitted trend with holdout error and its limitations", async () => {
    stubAuthenticated();
    openPage("/predictive-intelligence");
    render(<App />);

    expect(await screen.findByText("Revenue forecast")).toBeInTheDocument();
    expect(screen.getByText("holdout MAE 1.50")).toBeInTheDocument();
    expect(screen.getByText("Train periods")).toBeInTheDocument();
    expect(screen.getByText("Holdout periods")).toBeInTheDocument();
    expect(screen.getByTestId("forecast-limit")).toHaveTextContent(
      "Trained on 4 periods, validated on the last 1 (holdout)",
    );
    expect(screen.getByTestId("forecast-limit")).toHaveTextContent("Small dataset");
  });

  it("lists exactly the periods flagged by the modified z-score", async () => {
    stubAuthenticated();
    openPage("/predictive-intelligence");
    render(<App />);

    expect(await screen.findByTestId("anomaly-count")).toHaveTextContent("1");
    expect(screen.getByTestId("anomaly-median")).toHaveTextContent("43");
    expect(screen.getByTestId("anomaly-mad")).toHaveTextContent("2");
    const list = screen.getByTestId("anomaly-list");
    expect(list).toHaveTextContent("2026-12-10");
    expect(list).toHaveTextContent("8.42");
    expect(list).not.toHaveTextContent("2026-12-07");
  });

  it("scores churn risk per buyer with each component exposed", async () => {
    stubAuthenticated();
    openPage("/predictive-intelligence");
    render(<App />);

    const table = await screen.findByTestId("churn-table");
    expect(table).toHaveTextContent("dormant@example.com");
    expect(screen.getByTestId("risk-high")).toHaveTextContent("73% high");
    expect(screen.getByTestId("risk-low")).toHaveTextContent("18% low");
    expect(table).toHaveTextContent("154.32"); // CLV estimate
    expect(screen.getByText(/transparent heuristic over recency/)).toBeInTheDocument();
  });

  it("trains a model and records a new versioned run", async () => {
    stubAuthenticated();
    openPage("/predictive-intelligence");
    render(<App />);
    const user = userEvent.setup();

    const card = await screen.findByTestId("model-revenue_forecast");
    expect(card).toHaveTextContent("1 run");
    expect(card).toHaveTextContent("time-aware holdout");

    await user.click(screen.getByRole("button", { name: "Train revenue forecast" }));

    expect(await screen.findByTestId("model-revenue_forecast")).toHaveTextContent("2 runs");
    expect(screen.getByTestId("model-revenue_forecast")).toHaveTextContent("v2");
    expect(
      screen.getAllByText("ordinary least-squares trend with time-aware holdout").length,
    ).toBeGreaterThan(0);
  });

  it("surfaces an actionable error when the forecast cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/forecast": {
        status: 422,
        body: { detail: "Forecasting needs at least 6 periods; this range has 5." },
      },
    });
    openPage("/predictive-intelligence");
    render(<App />);

    expect(
      await screen.findByText(
        "Forecasting needs at least 6 periods; this range has 5.",
        {},
        { timeout: 8_000 },
      ),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
