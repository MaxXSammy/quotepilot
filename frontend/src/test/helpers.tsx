import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { vi } from "vitest";
import type { Role, Session } from "../api/client";
import { createQueryClient } from "../api/queryClient";
import { App } from "../App";

export const session = (roles: Role[]): Session => ({
  csrf_token: "token-123",
  user: { id: 1, email: "x@test.example", display_name: "Test Person", roles, active: true },
});

export type Reply = [status: number, body?: unknown];

export function stubApi(routes: Record<string, Reply>) {
  const fetchMock = vi.fn(async (url: string, options?: RequestInit) => {
    const [status, body] = routes[url] ?? [404, { detail: `Nicht gefunden: ${options?.method}` }];
    return new Response(status === 204 ? null : JSON.stringify(body), { status });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

export function renderApp(path = "/") {
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

export const config = (demo: boolean): Reply => [
  200,
  { demo_mode: demo, demo_reset_hours: 0, extraction_mode: "offline", model: null },
];
