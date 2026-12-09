import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import {
  membersFixture,
  profileFixture,
  stubAuthenticated,
  viewerWorkspacesFixture,
  workspacesFixture,
} from "./fixtures";

const settingsRoutes = {
  "/api/v1/workspaces/1/members": { body: membersFixture },
  "/api/v1/workspaces/1/profile": { body: profileFixture },
};

describe("workspace switching", () => {
  it("lists my workspaces and switches between them", async () => {
    stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    const switcher = await screen.findByTestId("workspace-switcher");
    await waitFor(() => expect(switcher).toHaveTextContent("Northwind Goods"));
    expect(switcher).toHaveTextContent("b2c");

    await user.click(switcher);
    await user.click(await screen.findByRole("menuitem", { name: /Helios Analytics/ }));

    expect(screen.getByTestId("workspace-switcher")).toHaveTextContent("Helios Analytics");
    expect(screen.getByTestId("workspace-switcher")).toHaveTextContent("b2b");
  });

  it("offers a way to create another workspace", async () => {
    stubAuthenticated();
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByTestId("workspace-switcher"));
    expect(await screen.findByRole("link", { name: /New workspace/ })).toBeInTheDocument();
  });

  it("creates a workspace with the chosen business model", async () => {
    const newWorkspace = {
      id: 3,
      name: "Acme Store",
      business_model: "b2c" as const,
      slug: "acme-store",
      description: "",
      is_demo: false,
      created_at: "2026-12-08T00:00:00",
      role: "owner" as const,
    };
    const fetchMock = stubAuthenticated({
      "POST /api/v1/workspaces": { status: 201, body: newWorkspace },
      // The server now knows about three workspaces.
      "/api/v1/workspaces": { body: [...workspacesFixture, newWorkspace] },
    });
    window.history.replaceState({}, "", "/workspaces/new");
    const user = userEvent.setup();
    render(<App />);

    await screen.findByRole("heading", { name: "New workspace" });
    await waitFor(() =>
      expect(screen.getByTestId("workspace-switcher")).toHaveTextContent("Northwind Goods"),
    );

    await user.type(screen.getByLabelText("Workspace name"), "Acme Store");
    await user.click(screen.getByRole("button", { name: "Create workspace" }));

    await waitFor(() =>
      expect(screen.getByTestId("workspace-switcher")).toHaveTextContent("Acme Store"),
    );
    expect(window.location.pathname).toBe("/");

    const post = fetchMock.mock.calls.find(([, init]) => init?.method === "POST");
    expect(post).toBeDefined();
    expect(JSON.parse(String(post?.[1]?.body))).toMatchObject({
      name: "Acme Store",
      business_model: "b2c",
    });
  });

  it("rejects a workspace name that is too short", async () => {
    stubAuthenticated();
    window.history.replaceState({}, "", "/workspaces/new");
    const user = userEvent.setup();
    render(<App />);

    await screen.findByRole("heading", { name: "New workspace" });
    await user.type(screen.getByLabelText("Workspace name"), "A");
    await user.click(screen.getByRole("button", { name: "Create workspace" }));

    expect(
      await screen.findByText("Workspace name must be at least 2 characters"),
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe("/workspaces/new");
  });
});

describe("workspace settings", () => {
  it("shows workspace details, business profile and the member list", async () => {
    stubAuthenticated(settingsRoutes);
    window.history.replaceState({}, "", "/settings");
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument();
    // The workspace list arrives asynchronously; wait for the real form.
    await waitFor(() => expect(screen.getByDisplayValue("Northwind Goods")).toBeInTheDocument());
    expect(await screen.findByDisplayValue("Northwind Goods LLC")).toBeInTheDocument();
    expect(await screen.findByText("analyst@demo.example")).toBeInTheDocument();
    expect(screen.getByText(/Roles: owner/)).toBeInTheDocument();
  });

  it("lets an owner change another member's role", async () => {
    stubAuthenticated({
      ...settingsRoutes,
      "PATCH /api/v1/workspaces/1/members/11": {
        body: { ...membersFixture[1], role: "admin" },
      },
    });
    window.history.replaceState({}, "", "/settings");
    const user = userEvent.setup();
    render(<App />);

    const roleSelect = await screen.findByLabelText("Role for analyst@demo.example");
    await user.selectOptions(roleSelect, "admin");

    expect(await screen.findByText(/Role updated to admin/)).toBeInTheDocument();
    expect(screen.queryByText(/Could not update role/)).not.toBeInTheDocument();
  });

  it("does not offer member management to a viewer", async () => {
    stubAuthenticated({
      "/api/v1/workspaces": { body: viewerWorkspacesFixture },
      ...settingsRoutes,
    });
    window.history.replaceState({}, "", "/settings");
    render(<App />);

    expect(await screen.findByText("analyst@demo.example")).toBeInTheDocument();
    // Read-only: no role dropdowns and no invite form.
    expect(screen.queryByLabelText(/Role for /)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Add member" })).not.toBeInTheDocument();
    await waitFor(() =>
      expect(
        screen.getByText("Your role (viewer) cannot edit workspace details."),
      ).toBeInTheDocument(),
    );
    expect(screen.getByDisplayValue("Northwind Goods")).toBeDisabled();
  });

  it("surfaces a backend rejection when saving fails", async () => {
    stubAuthenticated({
      ...settingsRoutes,
      "PATCH /api/v1/workspaces/1": {
        status: 403,
        body: { detail: "This action requires the 'admin' role or higher" },
      },
    });
    window.history.replaceState({}, "", "/settings");
    const user = userEvent.setup();
    render(<App />);

    await screen.findByRole("heading", { name: "Settings" });
    await waitFor(() => expect(screen.getByDisplayValue("Northwind Goods")).toBeInTheDocument());
    const nameInput = screen.getByDisplayValue("Northwind Goods");
    await user.clear(nameInput);
    await user.type(nameInput, "Renamed Goods");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(
      await screen.findByText("This action requires the 'admin' role or higher"),
    ).toBeInTheDocument();
  });
});
