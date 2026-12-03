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
export type TenderCreate = components["schemas"]["TenderCreate"];
export type Weights = components["schemas"]["Weights"];
export type Review = components["schemas"]["ReviewOut"];
export type Field = components["schemas"]["FieldOut"];
export type Slot = components["schemas"]["SlotOut"];
export type SourceDocument = components["schemas"]["DocumentOut"];
export type Correction = components["schemas"]["Correction"];
export type QualityRating = components["schemas"]["QualityRating"];
export type QuoteAdded = components["schemas"]["QuoteAdded"];
export type Decision = components["schemas"]["DecisionOut"];
export type DraftInput = components["schemas"]["DraftIn"];
export type StepInput = components["schemas"]["ActionIn"];
export type Step = components["schemas"]["Action"];
export type EmailDraft = components["schemas"]["Draft"];
export type LogEntry = components["schemas"]["AuditOut"];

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
  /** Sent as it is, instead of a JSON body. */
  file?: Blob;
  csrfToken?: string;
}

async function request<T>(path: string, { method = "GET", body, file, csrfToken }: Options = {}) {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (file) headers["Content-Type"] = "application/octet-stream";
  if (csrfToken) headers["X-CSRF-Token"] = csrfToken;

  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: file ?? (body === undefined ? undefined : JSON.stringify(body)),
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
  comparison: (id: number, preview?: Weights) =>
    request<Comparison>(
      `/tenders/${id}/comparison${preview ? `?${new URLSearchParams(Object.entries(preview).map(([key, value]) => [key, String(value)]))}` : ""}`,
    ),
  createTender: (body: TenderCreate, csrfToken: string) =>
    request<Tender>("/tenders", { method: "POST", body, csrfToken }),
  updateSettings: (id: number, body: SettingsUpdate, csrfToken: string) =>
    request<Tender>(`/tenders/${id}/settings`, { method: "PUT", body, csrfToken }),
  review: (tender: number, quote: number) =>
    request<Review>(`/tenders/${tender}/quotes/${quote}`),
  correct: (tender: number, quote: number, body: Correction, csrfToken: string) =>
    request<Review>(`/tenders/${tender}/quotes/${quote}/values`, {
      method: "PUT",
      body,
      csrfToken,
    }),
  rateQuality: (tender: number, quote: number, body: QualityRating, csrfToken: string) =>
    request<Review>(`/tenders/${tender}/quotes/${quote}/quality`, {
      method: "PUT",
      body,
      csrfToken,
    }),
  loadSampleQuote: (tender: number, csrfToken: string) =>
    request<QuoteAdded>(`/tenders/${tender}/sample-quotes`, { method: "POST", csrfToken }),
  uploadQuote: (tender: number, supplier: string, file: File, csrfToken: string) => {
    const query = new URLSearchParams({ supplier, filename: file.name });
    return request<QuoteAdded>(`/tenders/${tender}/documents?${query}`, {
      method: "POST",
      file,
      csrfToken,
    });
  },
  decision: (tender: number) => request<Decision>(`/tenders/${tender}/decision`),
  saveDraft: (tender: number, body: DraftInput, csrfToken: string) =>
    request<Decision>(`/tenders/${tender}/decision`, { method: "PUT", body, csrfToken }),
  step: (tender: number, body: StepInput, csrfToken: string) =>
    request<Decision>(`/tenders/${tender}/decision/actions`, { method: "POST", body, csrfToken }),
  emails: (tender: number) => request<EmailDraft[]>(`/tenders/${tender}/emails`),
  log: (tender: number) => request<LogEntry[]>(`/tenders/${tender}/audit`),
  paperUrl: (tender: number, kind: "pdf" | "xlsx") =>
    `/api/tenders/${tender}/decision/paper.${kind}`,
  /** A plain link, so the browser handles the download. */
  exportUrl: (id: number) => `/api/tenders/${id}/export.xlsx`,
};
