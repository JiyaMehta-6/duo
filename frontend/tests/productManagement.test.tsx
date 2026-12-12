import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { stubAuthenticated } from "./fixtures";

function openPage(path: string) {
  window.history.pushState({}, "", path);
}

describe("product management studio", () => {
  afterEach(() => {
    window.localStorage.clear();
  });

  it("shows RICE calculations and evidence provenance per feature", async () => {
    stubAuthenticated();
    openPage("/product-management");
    render(<App />);

    expect(await screen.findByTestId("feature-1")).toBeInTheDocument();
    expect(screen.queryByTestId("backlog-empty")).toBeNull();
    expect(screen.getByTestId("rice-1")).toHaveTextContent("800 = (1000 × 2 × 0.8) ÷ 2");
    expect(screen.getByTestId("evidence-1")).toHaveTextContent(
      "analytics · Metric: Revenue (currency)",
    );
    expect(screen.getByTestId("evidence-2")).toHaveTextContent("manual");
    expect(screen.getByTestId("evidence-note-2")).toHaveTextContent("Manual assumption");
    expect(screen.getByTestId("story-1")).toHaveTextContent("Download CSV · 2 criteria");
    expect(screen.getByTestId("stage-1")).toHaveTextContent("planned");
  });

  it("adds a feature and a user story through the forms", async () => {
    const mock = stubAuthenticated();
    openPage("/product-management");
    render(<App />);
    const user = userEvent.setup();

    await screen.findByTestId("feature-1");
    await user.type(screen.getByLabelText("Feature title"), "Dark mode");
    await user.click(screen.getByRole("button", { name: "Add feature" }));
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/backlog"),
        expect.objectContaining({ method: "POST" }),
      ),
    );

    const [addStoryButton] = screen.getAllByRole("button", { name: "+ Add user story" });
    await user.click(addStoryButton);
    await user.type(screen.getByLabelText("Story title"), "Keyboard shortcut");
    await user.type(screen.getByLabelText("Acceptance criteria (one per line)"), "Ctrl+E exports");
    await user.click(screen.getByRole("button", { name: "Save story" }));
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining("/api/v1/workspaces/1/backlog/1/stories"),
        expect.objectContaining({ method: "POST" }),
      ),
    );
  });

  it("splits the impact/effort matrix into median quadrants", async () => {
    stubAuthenticated();
    openPage("/product-management");
    render(<App />);

    expect(await screen.findByText("Quick win (2)")).toBeInTheDocument();
    expect(screen.getByText("Big bet (1)")).toBeInTheDocument();
    expect(screen.getByText("Fill-in (1)")).toBeInTheDocument();
    expect(screen.getByText("Time sink (1)")).toBeInTheDocument();
    expect(screen.getByText(/median effort and median impact/)).toBeInTheDocument();
  });

  it("groups the roadmap into milestones and counts unassigned work", async () => {
    stubAuthenticated();
    openPage("/product-management");
    render(<App />);

    const milestone = await screen.findByTestId("milestone-1");
    expect(milestone).toHaveTextContent("Q1 2026");
    expect(milestone).toHaveTextContent("2026-03-31");
    expect(milestone).toHaveTextContent("1 feature");
    expect(milestone).toHaveTextContent("RICE 800");
    expect(milestone).toHaveTextContent("Export centre");
    expect(screen.getByText("1 unassigned")).toBeInTheDocument();
  });

  it("reports post-release usage or an honest untracked note", async () => {
    stubAuthenticated();
    openPage("/product-management");
    render(<App />);

    expect(await screen.findByTestId("usage-users-1")).toHaveTextContent("2 users");
    expect(screen.getByTestId("usage-adoption-1")).toHaveTextContent("25% adoption");
    expect(screen.getByTestId("release-2")).toHaveTextContent("Not tracked");
    expect(screen.getByText(/Adoption = distinct subjects/)).toBeInTheDocument();
  });

  it("computes experiment lift and significance locally", async () => {
    stubAuthenticated();
    openPage("/product-management");
    render(<App />);

    const experiment = await screen.findByTestId("experiment-1");
    expect(experiment).toHaveTextContent("New checkout button");
    expect(screen.getByTestId("significant-1-green")).toHaveTextContent("significant");
    expect(experiment).toHaveTextContent("10.0%");
    expect(experiment).toHaveTextContent("<0.001");
    expect(experiment).toHaveTextContent("two-proportion z-test");
  });

  it("surfaces an actionable error when the backlog cannot load", async () => {
    stubAuthenticated({
      "/api/v1/workspaces/1/backlog": {
        status: 500,
        body: { detail: "Backlog unavailable" },
      },
    });
    openPage("/product-management");
    render(<App />);

    expect(
      await screen.findByText("Backlog unavailable", {}, { timeout: 8_000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
