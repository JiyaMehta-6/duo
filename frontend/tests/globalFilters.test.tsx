import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { isoDaysAgo, todayIso } from "../src/app/DateRangeProvider";
import { stubAuthenticated } from "./fixtures";

/**
 * The top-bar date range is a *global* filter: whatever module is open must
 * request it, changing it must re-request the open module, and the next
 * module must open with the same range (Phase 11).
 */
describe("global filters", () => {
  it("carries the active range into every module and re-requests on change", async () => {
    const mock = stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    // Default window: the last 90 days reaches the Overview scorecard.
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining(`scorecard?from=${isoDaysAgo(90)}`),
        expect.anything(),
      ),
    );
    expect(
      screen.getAllByText((text) => text.includes(isoDaysAgo(90)) && text.includes(todayIso()))
        .length,
    ).toBeGreaterThan(0);

    // Business Intelligence opens with the same default range.
    await user.click(await screen.findByRole("link", { name: "Business Intelligence" }));
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining(`pnl?from=${isoDaysAgo(90)}`),
        expect.anything(),
      ),
    );

    // One change in the top-bar selector re-requests the open module.
    await user.selectOptions(screen.getByLabelText("Date range"), "30d");
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining(`pnl?from=${isoDaysAgo(30)}`),
        expect.anything(),
      ),
    );
    expect(
      screen.getAllByText((text) => text.includes(isoDaysAgo(30)) && text.includes(todayIso()))
        .length,
    ).toBeGreaterThan(0);

    // The next module opens with the *same* range — the filter is global.
    await user.click(await screen.findByRole("link", { name: "Customer Intelligence" }));
    await waitFor(() =>
      expect(mock).toHaveBeenCalledWith(
        expect.stringContaining(`rfm?from=${isoDaysAgo(30)}`),
        expect.anything(),
      ),
    );
    // The overview's old 90-day window is gone everywhere.
    const stale = mock.mock.calls.filter(([input]) =>
      String(input).includes(`from=${isoDaysAgo(90)}`),
    );
    expect(stale.length).toBeGreaterThan(0); // it was used before the change
    expect(
      mock.mock.calls.some(
        ([input]) => String(input).includes("rfm?from=") && String(input).includes(isoDaysAgo(90)),
      ),
    ).toBe(false);
  });
});
