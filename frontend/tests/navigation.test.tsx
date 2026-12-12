import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { stubAuthenticated } from "./fixtures";

describe("navigation", () => {
  it("renders all ten primary navigation entries", async () => {
    stubAuthenticated();
    render(<App />);

    for (const label of [
      "Overview",
      "Business Intelligence",
      "Customer Intelligence",
      "Product Intelligence",
      "Market Intelligence",
      "Predictive Intelligence",
      "Product Management",
      "Decision Intelligence",
      "Data Studio",
      "Settings",
    ]) {
      expect(await screen.findByRole("link", { name: label })).toBeInTheDocument();
    }
  });

  it("navigates to a module and shows its shipped recommendations", async () => {
    stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    // Phases 4–10 shipped every module; Decision Intelligence is the last one
    // and renders real content instead of a pending placeholder.
    await user.click(await screen.findByRole("link", { name: "Decision Intelligence" }));

    await waitFor(() => {
      expect(screen.getByTestId("scan-rules")).toBeInTheDocument();
    });
    expect(
      await screen.findByRole("heading", { level: 1, name: "Decision Intelligence" }),
    ).toBeInTheDocument();
    // No module renders a pending placeholder any more (ADR-004 retires with
    // Phase 10): every route serves real, computed content.
    expect(screen.queryByText(/is scheduled for Phase/)).toBeNull();
  });

  it("shows a 404 page for unknown routes", async () => {
    stubAuthenticated();
    window.history.pushState({}, "", "/no-such-page");
    render(<App />);

    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });
});
