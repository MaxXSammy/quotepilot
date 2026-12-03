import type { components } from "./schema";

export type Session = components["schemas"]["SessionOut"];
export type User = components["schemas"]["UserOut"];
export type Role = components["schemas"]["Role"];
export type Persona = components["schemas"]["Persona"];
export type AppConfig = components["schemas"]["AppConfig"];
export type TenderSummary = components["schemas"]["TenderSummary"];
export type Tender = components["schemas"]["TenderOut"];
export type Comparison = components["schemas"]["ComparisonOut"];
export type QuoteResult = components["schemas"]["ResultOut"];
export type SettingsUpdate = components["schemas"]["SettingsUpdate"];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

interface Options {
  method?: "GET" | "POST" | "PUT";
  body?: unknown;
  csrfToken?: string;
}

async function request<T>(path: string, { method = "GET", body, csrfToken }: Options = {}) {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(0, "Der Server ist nicht erreichbar.");
  }
  if (!response.ok) {
    const data: unknown = await response.json().catch(() => null);
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new ApiError(
      response.status,
      typeof detail === "string" ? detail : "Die Anfrage ist fehlgeschlagen.",
    );
  }
  return (response.status === 204 ? undefined : await response.json()) as T;
}

export const api = {
  config: () => request<AppConfig>("/config"),
  /** Resolves to null if nobody is logged in. */
  session: async (): Promise<Session | null> => {
    try {
      return await request<Session>("/auth/me");
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null;
      throw error;
    }
  },
  login: (email: string, password: string) =>
    request<Session>("/auth/login", { method: "POST", body: { email, password } }),
  demoLogin: (persona: Persona) =>
    request<Session>("/auth/demo-login", { method: "POST", body: { persona } }),
  logout: (csrfToken: string) => request<void>("/auth/logout", { method: "POST", csrfToken }),
  users: () => request<User[]>("/users"),
  tenders: () => request<TenderSummary[]>("/tenders"),
  tender: (id: number) => request<Tender>(`/tenders/${id}`),
  comparison: (id: number) => request<Comparison>(`/tenders/${id}/comparison`),
  updateSettings: (id: number, body: SettingsUpdate, csrfToken: string) =>
    request<Tender>(`/tenders/${id}/settings`, { method: "PUT", body, csrfToken }),
  /** A plain link, so the browser handles the download. */
  exportUrl: (id: number) => `/api/tenders/${id}/export.xlsx`,
};
