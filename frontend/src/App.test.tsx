import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import type { Role, Session } from "./api/client";
import { createQueryClient } from "./api/queryClient";
import { App } from "./App";

const session = (roles: Role[]): Session => ({
  csrf_token: "token-123",
  user: { id: 1, email: "x@test.example", display_name: "Test Person", roles, active: true },
});

type Reply = [status: number, body?: unknown];

function stubApi(routes: Record<string, Reply>) {
  const fetchMock = vi.fn(async (url: string) => {
    const [status, body] = routes[url] ?? [404, { detail: "Nicht gefunden." }];
    return new Response(status === 204 ? null : JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderApp() {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

const loggedOut: Reply = [401, { detail: "Bitte anmelden." }];
const config = (demo: boolean): Reply => [200, { demo_mode: demo, extraction_mode: "offline" }];

describe("login", () => {
  it("offers one-click logins only in demo mode", async () => {
    stubApi({ "/api/auth/me": loggedOut, "/api/config": config(false) });
    renderApp();

    expect(await screen.findByRole("button", { name: "Anmelden" })).toBeInTheDocument();
    expect(screen.queryByText("Demo: Ein-Klick-Login")).not.toBeInTheDocument();
  });

  it("shows the server's message when the login fails", async () => {
    stubApi({
      "/api/auth/me": loggedOut,
      "/api/config": config(false),
      "/api/auth/login": [401, { detail: "E-Mail oder Passwort ist falsch." }],
    });
    renderApp();
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("E-Mail"), "x@test.example");
    await user.type(screen.getByLabelText("Passwort"), "wrong");
    await user.click(screen.getByRole("button", { name: "Anmelden" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Passwort ist falsch");
  });

  it("opens the dashboard after a demo login, with the running mode visible", async () => {
    stubApi({
      "/api/auth/me": loggedOut,
      "/api/config": config(true),
      "/api/auth/demo-login": [200, session(["buyer"])],
    });
    renderApp();

    await userEvent.click(await screen.findByRole("button", { name: "Einkäufer" }));

    expect(await screen.findByRole("heading", { name: "Übersicht" })).toBeInTheDocument();
    expect(screen.getByText("Modus: Offline (Regeln, ohne KI)")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Benutzer" })).not.toBeInTheDocument();
  });
});

describe("logged in", () => {
  it("shows the user list link to admins", async () => {
    stubApi({
      "/api/auth/me": [200, session(["admin"])],
      "/api/config": config(false),
      "/api/users": [200, [session(["admin"]).user]],
    });
    renderApp();

    await userEvent.click(await screen.findByRole("link", { name: "Benutzer" }));

    expect(await screen.findByRole("cell", { name: "x@test.example" })).toBeInTheDocument();
  });

  it("sends the CSRF token on logout and returns to the login page", async () => {
    const fetchMock = stubApi({
      "/api/auth/me": [200, session(["buyer"])],
      "/api/config": config(false),
      "/api/auth/logout": [204],
    });
    renderApp();

    await userEvent.click(await screen.findByRole("button", { name: "Abmelden" }));

    expect(await screen.findByRole("button", { name: "Anmelden" })).toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/auth/logout",
      expect.objectContaining({ headers: { "X-CSRF-Token": "token-123" } }),
    );
  });

  it("returns to the login page when the session has expired", async () => {
    stubApi({
      "/api/auth/me": [200, session(["admin"])],
      "/api/config": config(false),
      "/api/users": loggedOut,
    });
    renderApp();

    await userEvent.click(await screen.findByRole("link", { name: "Benutzer" }));

    expect(await screen.findByRole("button", { name: "Anmelden" })).toBeInTheDocument();
  });

  it("offers a retry when the server cannot be reached", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("offline")));
    renderApp();

    expect(await screen.findByRole("alert")).toHaveTextContent("Server ist nicht erreichbar");
    expect(screen.getByRole("button", { name: "Erneut versuchen" })).toBeInTheDocument();
  });
});
