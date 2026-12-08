import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { dbHealthFixture, healthFixture, stubFetch } from "./fixtures";

describe("navigation", () => {
  it("renders all ten primary navigation entries", async () => {
    stubFetch({
      "/api/v1/health": { body: healthFixture },
      "/api/v1/health/db": { body: dbHealthFixture },
    });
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
      expect(screen.getByRole("link", { name: label })).toBeInTheDocument();
    }
  });

  it("navigates to a module and shows its honest pending state", async () => {
    stubFetch({
      "/api/v1/health": { body: healthFixture },
      "/api/v1/health/db": { body: dbHealthFixture },
    });
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("link", { name: "Business Intelligence" }));

    await waitFor(() => {
      expect(
        screen.getByText(/Business Intelligence is scheduled for Phase 4/),
      ).toBeInTheDocument();
    });
    expect(screen.getByTestId("module-pending")).toBeInTheDocument();
  });

  it("shows a 404 page for unknown routes", async () => {
    stubFetch({
      "/api/v1/health": { body: healthFixture },
      "/api/v1/health/db": { body: dbHealthFixture },
    });
    window.history.pushState({}, "", "/no-such-page");
    render(<App />);

    expect(await screen.findByText("Page not found")).toBeInTheDocument();
  });
});
