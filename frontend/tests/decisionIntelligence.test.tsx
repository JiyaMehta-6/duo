import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { stubAuthenticated } from "./fixtures";

function openPage(path: string) {
  window.history.pushState({}, "", path);
}

describe("decision intelligence", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows the summary strip and the evidence behind each recommendation", async () => {
    stubAuthenticated();
    openPage("/decision-intelligence");
    render(<App />);

    expect(await screen.findByTestId("recommendation-1")).toBeInTheDocument();
    expect(screen.getByTestId("summary-total")).toHaveTextContent("4");
    expect(screen.getByTestId("summary-total")).toHaveTextContent("2 open");
    expect(screen.getByTestId("summary-outcomes")).toHaveTextContent("2");
    expect(screen.getByTestId("summary-outcomes")).toHaveTextContent("1 of 1 rated useful");
    expect(screen.getByTestId("summary-usefulness")).toHaveTextContent("100%");
    expect(screen.getByTestId("summary-delta")).toHaveTextContent("+25");

    // Decline evidence: rule, range, hand-computed metric and strength.
    expect(screen.getByTestId("evidence-1")).toHaveTextContent(
      "revenue_decline · revenue · 2026-01-11 – 2026-01-20",
    );
    expect(screen.getByTestId("metric-1-0")).toHaveTextContent("revenue 500 vs 1000 (-0.5)");
    expect(screen.getByTestId("confidence-1")).toHaveTextContent("Evidence strength 0.9");
    expect(screen.getByTestId("priority-1")).toHaveTextContent("critical");
    expect(screen.getByTestId("status-1")).toHaveTextContent("detected");
    expect(screen.getByTestId("recommendation-2")).toHaveTextContent(
      "transparent heuristic, not a trained classifier",
    );
  });

  it("labels an unrated outcome honestly instead of counting it useful", async () => {
    stubAuthenticated();
    openPage("/decision-intelligence");
    render(<App />);

    const row = await screen.findByTestId("recommendation-4");
    expect(within(row).getByTestId("outcome-4-10")).toHaveTextContent("Not rated");
    expect(within(row).getByTestId("outcome-4-10")).toHaveTextContent("no metric delta");
    expect(within(row).getByTestId("outcome-4-10")).toHaveTextContent("No baseline captured");
    // The rated outcome shows its measured delta instead.
    expect(screen.getByTestId("outcome-3-9")).toHaveTextContent("Useful");
    expect(screen.getByTestId("outcome-3-9")).toHaveTextContent("delta +25");
  });

  it("runs a rule scan against the active date range", async () => {
    const mock = stubAuthenticated();
    openPage("/decision-intelligence");
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByTestId("scan-rules"));
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/decisions/scan?from="),
        expect.objectContaining({ method: "POST" }),
      ),
    );
    expect(await screen.findByTestId("scan-note")).toHaveTextContent("1 created · 0 skipped");
    expect(screen.getByTestId("scan-note")).toHaveTextContent("never duplicates advice");
  });

  it("walks a recommendation through its allowed transitions only", async () => {
    const mock = stubAuthenticated();
    openPage("/decision-intelligence");
    render(<App />);
    const user = userEvent.setup();

    expect(await screen.findByTestId("transition-1-reviewed")).toBeInTheDocument();
    expect(screen.getByTestId("transition-1-rejected")).toBeInTheDocument();
    // implemented rows advance only by recording an outcome — no status buttons.
    expect(screen.queryByTestId("transition-2-reviewed")).toBeNull();
    expect(screen.getByTestId("open-outcome-2")).toBeInTheDocument();

    await user.click(screen.getByTestId("transition-1-reviewed"));
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/decisions/recommendations/1"),
        expect.objectContaining({
          method: "PATCH",
          body: JSON.stringify({ status: "reviewed" }),
        }),
      ),
    );
  });

  it("records an outcome with before and after values", async () => {
    const mock = stubAuthenticated();
    openPage("/decision-intelligence");
    render(<App />);
    const user = userEvent.setup();

    await user.click(await screen.findByTestId("open-outcome-2"));
    await user.selectOptions(screen.getByLabelText("Was it useful?"), "true");
    await user.type(screen.getByLabelText("Metric name"), "churn_risk");
    await user.type(screen.getByLabelText("Before"), "3");
    await user.type(screen.getByLabelText("After"), "1");
    await user.click(screen.getByTestId("submit-outcome-2"));

    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/decisions/recommendations/2/outcomes"),
        expect.objectContaining({
          method: "POST",
          body: JSON.stringify({
            was_useful: true,
            metric_name: "churn_risk",
            metric_before: 3,
            metric_after: 1,
            notes: "",
          }),
        }),
      ),
    );
  });

  it("filters recommendations by status", async () => {
    const mock = stubAuthenticated();
    openPage("/decision-intelligence");
    render(<App />);
    const user = userEvent.setup();

    await user.selectOptions(await screen.findByTestId("filter-status"), "rejected");
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/decisions/recommendations?status=rejected"),
        expect.anything(),
      ),
    );
  });

  it("shows an honest empty state when no rules fire", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/decisions/recommendations": {
        body: {
          items: [],
          total: 0,
          statuses: {
            detected: 0,
            reviewed: 0,
            accepted: 0,
            rejected: 0,
            implemented: 0,
            outcome_measured: 0,
          },
          priorities: { low: 0, medium: 0, high: 0, critical: 0 },
          note: "Newest first; status and priority counts are workspace-wide, not filtered.",
        },
      },
      "/api/v1/workspaces/1/decisions/summary": {
        body: {
          total: 0,
          statuses: {
            detected: 0,
            reviewed: 0,
            accepted: 0,
            rejected: 0,
            implemented: 0,
            outcome_measured: 0,
          },
          priorities: { low: 0, medium: 0, high: 0, critical: 0 },
          outcomes_recorded: 0,
          rated: 0,
          useful: 0,
          usefulness_rate: null,
          avg_metric_delta: null,
          note: "No outcomes recorded yet.",
        },
      },
    });
    openPage("/decision-intelligence");
    render(<App />);

    expect(await screen.findByTestId("recommendations-empty")).toBeInTheDocument();
    expect(screen.getByTestId("summary-total")).toHaveTextContent("0");
    // Nothing measured is shown as nothing measured, never as 0 %.
    expect(screen.getByTestId("summary-usefulness")).toHaveTextContent("—");
    expect(screen.getByTestId("summary-delta")).toHaveTextContent("—");
    expect(screen.getByTestId("summary-usefulness")).toHaveTextContent("only explicitly rated");
  });
});
