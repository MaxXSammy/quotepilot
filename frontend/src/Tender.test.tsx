import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Comparison, QuoteResult, Role, Tender, TenderSummary } from "./api/client";
import { config, renderApp, session, stubApi, type Reply } from "./test/helpers";

const summary: TenderSummary = {
  id: 1,
  title: "Testausschreibung",
  sample: true,
  position_count: 1,
  quote_count: 2,
  ranked_count: 1,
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
  knockout: { max_lead_days: 35, min_quality: null, require_iso9001: false },
  positions: [{ number: 1, article: "Dichtung", quantity: 2000, unit: "Stk" }],
  fx_rates: [],
  quotes: [],
  sample_quotes_waiting: 0,
  uploads_allowed: true,
  decision_status: null,
  locked: false,
};

const ranked: QuoteResult = {
  quote_id: 1,
  supplier: "Erste AG",
  suspicious: false,
  questions: [],
  status: "ranked",
  rank: 1,
  score: "97.25",
  subscores: { price: "100.00", lead_time: "100.00", payment: "100.00", quality: "80.00" },
  above_cheapest_eur: "0.00",
  reasons: [],
  currency: "EUR",
  lead_time_days: 14,
  payment_days: 45,
  quality_rating: 4,
  totals: {
    goods_value: "8000.00",
    skonto_percent: "2",
    skonto_amount: "160.00",
    freight: "100.00",
    rate: "1",
    total: "7940.00",
    total_eur: "7940.00",
    total_eur_with_skonto: "7940.00",
    total_eur_without_skonto: "8100.00",
  },
  lines: [
    {
      position: 1,
      article: "Dichtung",
      unit: "Stk",
      needed: 2000,
      ordered: 2500,
      excess: 500,
      unit_price: "3.2000",
      price_unit: 1,
      amount: "8000.00",
      hints: [],
    },
  ],
};

const open: QuoteResult = {
  ...ranked,
  quote_id: 2,
  supplier: "Zweite KG",
  status: "needs_review",
  rank: null,
  score: null,
  subscores: null,
  above_cheapest_eur: null,
  reasons: ["Fracht fehlt"],
  totals: null,
  lines: [],
};

const comparison: Comparison = {
  tender_id: 1,
  title: "Testausschreibung",
  sample: true,
  skonto_enabled: true,
  weights: tender.weights,
  results: [ranked, open],
};

const routes = (roles: Role[], extra: Record<string, Reply> = {}): Record<string, Reply> => ({
  "/api/auth/me": [200, session(roles)],
  "/api/config": config(false),
  "/api/tenders": [200, [summary]],
  "/api/tenders/1": [200, tender],
  "/api/tenders/1/comparison": [200, comparison],
  ...extra,
});

describe("comparison", () => {
  it("shows ranking, open checks, warnings and the export link", async () => {
    stubApi(routes(["approver"]));
    renderApp("/vergleich");

    const ranking = await screen.findByRole("list", { name: "Rangfolge" });
    const first = within(ranking).getByText("1. Erste AG").closest("li")!;
    expect(first).toHaveTextContent("97,25 Punkte");
    expect(first).toHaveTextContent("7.940,00 €");
    expect(screen.getByRole("region", { name: "Empfehlung" })).toHaveTextContent(
      "das günstigste bewertete Angebot",
    );
    expect(screen.getByText("Zweite KG:").closest("li")).toHaveTextContent(
      "Prüfung nötig – Fracht fehlt",
    );
    expect(screen.getByText(/Übermenge 500/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Als Excel exportieren" })).toHaveAttribute(
      "href",
      "/api/tenders/1/export.xlsx",
    );
  });

  it("explains to admins why there is nothing to see, without asking the server", async () => {
    const fetchMock = stubApi(routes(["admin"]));
    renderApp("/vergleich");

    expect(await screen.findByText(/nur Einkäufer und Freigeber/)).toBeInTheDocument();
    expect(fetchMock.mock.calls.map(([url]) => url)).not.toContain("/api/tenders");
  });
});

describe("tender settings", () => {
  it("are read-only for approvers", async () => {
    stubApi(routes(["approver"]));
    renderApp("/ausschreibung");

    expect(await screen.findByLabelText("Skonto abziehen")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Speichern" })).not.toBeInTheDocument();
  });

  it("cannot be saved while the weights do not add up to 100", async () => {
    stubApi(routes(["buyer"]));
    renderApp("/ausschreibung");
    const field = await screen.findByLabelText("Gewicht Gesamtkosten (%)");

    await userEvent.clear(field);
    await userEvent.type(field, "70");

    expect(screen.getByRole("alert")).toHaveTextContent("aktuell 110");
    expect(screen.getByRole("button", { name: "Speichern" })).toBeDisabled();
  });

  it("are saved with version and CSRF token, and a conflict is explained", async () => {
    const fetchMock = stubApi(
      routes(["buyer"], { "/api/tenders/1/settings": [409, { detail: "Inzwischen geändert." }] }),
    );
    renderApp("/ausschreibung");

    await userEvent.click(await screen.findByLabelText("Skonto abziehen"));
    await userEvent.click(screen.getByRole("button", { name: "Speichern" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Inzwischen geändert.");
    expect(screen.getByRole("button", { name: "Neu laden" })).toBeInTheDocument();
    const [, options] = fetchMock.mock.calls.find(([url]) => url === "/api/tenders/1/settings")!;
    expect(options).toMatchObject({ method: "PUT", headers: { "X-CSRF-Token": "token-123" } });
    expect(JSON.parse(options!.body as string)).toMatchObject({
      version: 3,
      skonto_enabled: false,
      knockout: { max_lead_days: 35, min_quality: null },
    });
  });
});
