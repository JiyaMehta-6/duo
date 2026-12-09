import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { App } from "../src/app/App";
import { getToken } from "../src/services/api";
import {
  authenticatedRoutes,
  seedSession,
  stubAuthenticated,
  stubFetch,
  userFixture,
  workspacesFixture,
} from "./fixtures";

describe("authentication", () => {
  it("redirects anonymous visitors to the sign-in screen", async () => {
    stubFetch({});
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Sign in to DUO" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/login");
    expect(getToken()).toBeNull();
  });

  it("signs in with valid credentials and reaches the overview", async () => {
    stubFetch({
      ...authenticatedRoutes(),
      "/api/v1/auth/login": {
        body: { access_token: "issued-token", token_type: "bearer", user: userFixture },
      },
    });
    const user = userEvent.setup();
    render(<App />);

    await screen.findByRole("heading", { name: "Sign in to DUO" });
    await user.type(screen.getByLabelText("Email"), "duo@demo.example");
    await user.type(screen.getByLabelText("Password"), "duo-demo-1234");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Northwind Goods")).toBeInTheDocument();
    expect(getToken()).toBe("issued-token");
    expect(window.location.pathname).toBe("/");
  });

  it("shows the server's rejection for bad credentials and keeps no token", async () => {
    stubFetch({
      "/api/v1/auth/login": {
        status: 401,
        body: { detail: "Incorrect email or password" },
      },
    });
    const user = userEvent.setup();
    render(<App />);

    await screen.findByRole("heading", { name: "Sign in to DUO" });
    await user.type(screen.getByLabelText("Email"), "duo@demo.example");
    await user.type(screen.getByLabelText("Password"), "wrong-password");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByText("Incorrect email or password")).toBeInTheDocument();
    expect(getToken()).toBeNull();
    expect(window.location.pathname).toBe("/login");
  });

  it("validates the registration form before calling the API", async () => {
    stubFetch({});
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("link", { name: "Create an account" }));
    await screen.findByRole("heading", { name: "Create your account" });
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Enter a valid email address")).toBeInTheDocument();
    expect(screen.getByText("Password must be at least 8 characters")).toBeInTheDocument();
    expect(screen.getByText("Tell us your name")).toBeInTheDocument();
  });

  it("creates an account and starts a session", async () => {
    stubFetch({
      ...authenticatedRoutes(),
      "/api/v1/auth/register": {
        status: 201,
        body: {
          access_token: "brand-new-token",
          token_type: "bearer",
          user: { ...userFixture, email: "ada@example.com", full_name: "Ada Lovelace" },
        },
      },
    });
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("link", { name: "Create an account" }));
    await user.type(screen.getByLabelText("Full name"), "Ada Lovelace");
    await user.type(screen.getByLabelText("Email"), "ada@example.com");
    await user.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await user.click(screen.getByRole("button", { name: "Create account" }));

    expect(await screen.findByText("Northwind Goods")).toBeInTheDocument();
    expect(getToken()).toBe("brand-new-token");
    expect(workspacesFixture).toHaveLength(2);
  });

  it("returns signed-in users to the app instead of the login screen", async () => {
    seedSession();
    stubAuthenticated();
    render(<App />);

    expect(await screen.findByText("Northwind Goods")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Sign in to DUO" })).not.toBeInTheDocument();
  });
});
