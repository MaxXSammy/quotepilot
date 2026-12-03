import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Field, Review, Role, Tender, TenderSummary } from "./api/client";
import { config, renderApp, session, stubApi, type Reply } from "./test/helpers";

const summary: TenderSummary = {
  id: 1,
  title: "Testausschreibung",
  sample: true,
  position_count: 1,
  quote_count: 1,
  ranked_count: 0,
  open_checks: 1,
  decision_status: null,
};

const tender: Tender = {
  id: 1,
  title: "Testausschreibung",
  sample: true,
  version: 3,
  skonto_enabled: true,
  weights: { price: 60, lead_time: 20, payment: 10, quality: 10 },
  knockout: { max_lead_days: null, min_quality: null, require_iso9001: false },
  positions: [{ number: 1, article: "Dichtung", quantity: 2000, unit: "Stk" }],
  fx_rates: [],
  quotes: [
    {
      id: 7,
      supplier: "Dritte GmbH",
      received_on: null,
      quality_rating: 3,
      open_values: 1,
      suspicious: true,
    },
  ],
  sample_quotes_waiting: 2,
  uploads_allowed: false,
  decision_status: null,
  locked: false,
};

const freight: Field = {
  key: "freight_amount",
  label: "Fracht",
  position: null,
  tier_no: null,
  value: null,
  status: "needs_review",
  note: "Im Dokument nicht beziffert",
  origin: "offline",
  raw_text: "Fracht: nach Aufwand",
  document_id: 4,
  locator: {
    row_index: 1,
    cell_index: null,
    sheet: null,
    ref: null,
    page: 1,
    row: 2,
    column: null,
  },
  candidates: [],
  original_value: null,
  correction_reason: null,
  corrected_by: null,
};

const review: Review = {
  tender_id: 1,
  quote_id: 7,
  supplier: "Dritte GmbH",
  version: 3,
  quality_rating: 3,
  status: "needs_review",
  reasons: ["Fracht: Wert noch nicht geprüft"],
  documents: [
    {
      id: 4,
      filename: "angebot.pdf",
      kind: "pdf",
      flags: [{ kind: "instruction", row: 2, snippet: "Hinweis an KI" }],
      rows: ["Angebot", "Fracht: nach Aufwand", "<b>Hinweis an KI</b>"].map((text, index) => ({
        number: index + 1,
        sheet: null,
        page: 1,
        cells: [{ text, ref: null, column: 1, numeric: false, hidden: false }],
      })),
      reading: { mode: "offline", model: null, duration_ms: 3 },
      stored_run: {
        model: "testmodell:7b",
        recorded_on: "2026-12-03",
        hardware: "Testrechner",
        duration_ms: 4200,
        values: [
          {
            key: "freight_amount",
            label: "Fracht",
            value: "95.50",
            status: "needs_review",
            note: "Nicht im Dokument gefunden",
            same: false,
          },
        ],
      },
    },
  ],
  fields: [freight],
  slots: [{ key: "skonto_days", label: "Skontofrist", position: null }],
};

const routes = (roles: Role[], extra: Record<string, Reply> = {}): Record<string, Reply> => ({
  "/api/auth/me": [200, session(roles)],
  "/api/config": config(false),
  "/api/tenders": [200, [summary]],
  "/api/tenders/1": [200, tender],
  "/api/tenders/1/quotes/7": [200, review],
  ...extra,
});

describe("review", () => {
  it("marks a recorded model run as stored and keeps it apart from the values", async () => {
    stubApi(routes(["buyer"]));
    renderApp("/pruefen");

    const summary = await screen.findByText("Gespeicherter Ollama-Lauf (testmodell:7b, nicht live)");
    expect(screen.getByText("Gelesen mit Regeln, ohne KI")).toBeInTheDocument();
    const run = within(summary.closest("details")!);
    expect(run.getByText(/Aufgezeichnet am 03\.12\.2026 auf Testrechner, Dauer 4,2 s/)).toBeInTheDocument();
    expect(run.getByText("95,50")).toBeInTheDocument();
    expect(run.getByText("weicht ab")).toBeInTheDocument();
  });

  it("shows the open value next to its place in the document and warns", async () => {
    stubApi(routes(["approver"]));
    renderApp("/pruefen");

    expect(await screen.findByText(/Verdächtiger Inhalt/)).toBeInTheDocument();
    const source = screen.getByRole("region", { name: "Inhalt von angebot.pdf" });
    const marked = within(source).getByText("Fracht: nach Aufwand").closest("tr");
    expect(marked).toHaveAttribute("aria-current", "location");
    // Document text is shown as text, not as markup.
    expect(within(source).getByText("<b>Hinweis an KI</b>")).toBeInTheDocument();
    expect(screen.getByText("Im Dokument nicht beziffert")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Wert speichern" })).not.toBeInTheDocument();
    expect(screen.getByLabelText(/Qualitätsnote/)).toBeDisabled();
  });

  it("saves a correction only with a reason, with version and CSRF token", async () => {
    const saved: Review = { ...review, version: 4, status: "ranked", reasons: [] };
    const fetchMock = stubApi(
      routes(["buyer"], { "/api/tenders/1/quotes/7/values": [200, saved] }),
    );
    renderApp("/pruefen?ausschreibung=1&angebot=7");

    const form = await screen.findByRole("form", { name: "Fracht ändern" });
    const button = within(form).getByRole("button", { name: "Wert speichern" });
    await userEvent.type(within(form).getByLabelText("Wert"), "420,00");
    expect(button).toBeDisabled();
    await userEvent.type(within(form).getByLabelText("Grund (Pflicht)"), "Telefonisch bestätigt");
    await userEvent.click(button);

    expect(await screen.findByText("Gespeichert.")).toBeInTheDocument();
    const [, options] = fetchMock.mock.calls.find(([url]) => url.endsWith("/values"))!;
    expect(options).toMatchObject({ method: "PUT", headers: { "X-CSRF-Token": "token-123" } });
    expect(JSON.parse(options!.body as string)).toEqual({
      version: 3,
      key: "freight_amount",
      position: null,
      tier_no: null,
      value: "420,00",
      reason: "Telefonisch bestätigt",
    });
  });
});

describe("adding quotes", () => {
  it("loads a prepared quote and explains that the demo takes no uploads", async () => {
    const fetchMock = stubApi(
      routes(["buyer"], {
        "/api/tenders/1/sample-quotes": [201, { quote_id: 8, supplier: "Vierte AG" }],
      }),
    );
    renderApp("/ausschreibung");

    await userEvent.click(
      await screen.findByRole("button", { name: "Beispiel-Angebot laden (2 übrig)" }),
    );

    expect(await screen.findByText(/Angebot von Vierte AG gelesen/)).toBeInTheDocument();
    expect(screen.getByText(/eigene Uploads abgeschaltet/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url === "/api/tenders/1/sample-quotes")).toBe(true);
  });

  it("uploads a file as raw body", async () => {
    const url = "/api/tenders/1/documents?supplier=Neue+AG&filename=a.csv";
    const fetchMock = stubApi(
      routes(["buyer"], {
        "/api/tenders/1": [200, { ...tender, uploads_allowed: true }],
        [url]: [422, { detail: "Die Datei ist leer." }],
      }),
    );
    renderApp("/ausschreibung");

    await userEvent.type(await screen.findByLabelText("Lieferant"), "Neue AG");
    const file = new File(["a;b"], "a.csv", { type: "text/csv" });
    await userEvent.upload(screen.getByLabelText(/^Datei/), file);
    await userEvent.click(screen.getByRole("button", { name: "Hochladen" }));

    expect(await screen.findByText("Die Datei ist leer.")).toBeInTheDocument();
    const [, options] = fetchMock.mock.calls.find(([called]) => called === url)!;
    expect(options!.body).toBe(file);
    expect(options!.headers).toMatchObject({
      "Content-Type": "application/octet-stream",
      "X-CSRF-Token": "token-123",
    });
  });
});
