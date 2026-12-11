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

  it("navigates to a module and shows its honest pending state", async () => {
    stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    // Phases 4–6 shipped BI, Customer and Product Intelligence, Phase 7 Market
    // Intelligence; the next module (Predictive Intelligence) is still pending.
    await user.click(await screen.findByRole("link", { name: "Predictive Intelligence" }));

    await waitFor(() => {
      expect(
        screen.getByText(/Predictive Intelligence is scheduled for Phase 8/),
      ).toBeInTheDocument();
    });
    expect(screen.getByTestId("module-pending")).toBeInTheDocument();
  });

  it("shows a 404 page for unknown routes", async () => {
    stubAuthenticated();
    window.history.pushState({}, "", "/no-such-page");
    render(<App />);

    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });
});
