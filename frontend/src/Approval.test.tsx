import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { Decision, LogEntry, Role, TenderSummary } from "./api/client";
import { config, renderApp, session, stubApi, type Reply } from "./test/helpers";

const summary: TenderSummary = {
  id: 1,
  title: "Testausschreibung",
  sample: true,
  position_count: 1,
  quote_count: 1,
  ranked_count: 1,
  open_checks: 0,
  decision_status: "submitted",
};

const submitted: Decision = {
  tender_id: 1,
  tender_version: 5,
  decision: {
    quote_id: 1,
    supplier: "Erste AG",
    justification: "Bestes Angebot im Vergleich.",
    risks: "",
    assumptions: "",
    status: "submitted",
    status_label: "zur Freigabe",
    version: 2,
  },
  snapshot: {
    tender_id: 1,
    title: "Testausschreibung",
    sample: true,
    skonto_enabled: true,
    weights: { price: 60, lead_time: 20, payment: 10, quality: 10 },
    results: [],
    taken_at: "2026-12-03T10:00:00Z",
    knockout: { max_lead_days: null, min_quality: null, require_iso9001: false },
    positions: [],
    fx_rates: [],
    chosen_quote_id: 1,
    findings: ["Zweite KG ist nicht bewertet."],
  },
  frozen: true,
  choices: [],
  can_edit: false,
  actions: ["approve", "reject"],
  approval_blocked: null,
  history: [],
};

const draft: Decision = {
  ...submitted,
  decision: null,
  frozen: false,
  can_edit: true,
  actions: [],
  choices: [{ quote_id: 1, supplier: "Erste AG", rank: 1, score: "97.25", total_eur: "100.00" }],
};

const routes = (roles: Role[], extra: Record<string, Reply>): Record<string, Reply> => ({
  "/api/auth/me": [200, session(roles)],
  "/api/config": config(false),
  "/api/tenders": [200, [summary]],
  "/api/tenders/1/emails": [200, []],
  ...extra,
});

describe("approval", () => {
  it("lets an approver reject only with a comment and sends the version", async () => {
    const url = "/api/tenders/1/decision/actions";
    const fetchMock = stubApi(
      routes(["approver"], {
        "/api/tenders/1/decision": [200, submitted],
        [url]: [403, { detail: "Vier-Augen-Prinzip: nein." }],
      }),
    );
    renderApp("/freigabe");

    const reject = await screen.findByRole("button", { name: "Zurückweisen" });
    expect(reject).toBeDisabled();
    expect(screen.getByText("Zweite KG ist nicht bewertet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Als PDF exportieren" })).toHaveAttribute(
      "href",
      "/api/tenders/1/decision/paper.pdf",
    );
    await userEvent.type(screen.getByLabelText(/Kommentar/), "Bitte nacharbeiten");
    await userEvent.click(reject);

    expect(await screen.findByRole("alert")).toHaveTextContent("Vier-Augen-Prinzip");
    const [, options] = fetchMock.mock.calls.find(([called]) => called === url)!;
    expect(options).toMatchObject({ method: "POST", headers: { "X-CSRF-Token": "token-123" } });
    expect(JSON.parse(options!.body as string)).toMatchObject({
      action: "reject",
      version: 2,
      comment: "Bitte nacharbeiten",
    });
  });

  it("explains why a contributor cannot approve", async () => {
    stubApi(
      routes(["buyer", "approver"], {
        "/api/tenders/1/decision": [
          200,
          { ...submitted, actions: ["withdraw", "reject"], approval_blocked: "Vier-Augen: du." },
        ],
      }),
    );
    renderApp("/freigabe");

    expect(await screen.findByText("Vier-Augen: du.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Freigeben" })).not.toBeInTheDocument();
  });

  it("saves a draft only with a chosen quote and a justification", async () => {
    stubApi(routes(["buyer"], { "/api/tenders/1/decision": [200, draft] }));
    renderApp("/freigabe");
    const save = await screen.findByRole("button", { name: "Entwurf speichern" });

    await userEvent.selectOptions(screen.getByLabelText(/Gewähltes Angebot/), "1");
    expect(save).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Begründung (Pflicht)"), "Bestes Angebot.");

    expect(save).toBeEnabled();
  });

  it("marks e-mail arguments as internal", async () => {
    stubApi(
      routes(["approver"], {
        "/api/tenders/1/decision": [200, submitted],
        "/api/tenders/1/emails": [
          200,
          [
            {
              kind: "query",
              quote_id: 1,
              supplier: "Erste AG",
              subject: "Rückfrage",
              body: "Sehr geehrte Damen und Herren,",
              arguments: ["3 % teurer."],
            },
          ],
        ],
      }),
    );
    renderApp("/freigabe");

    await userEvent.click(await screen.findByText("Rückfrage an Erste AG"));

    expect(screen.getByText("Nur intern, nicht Teil der E-Mail:")).toBeInTheDocument();
    expect((screen.getByLabelText("Entwurf") as HTMLTextAreaElement).value).not.toContain("3 %");
  });
});

describe("log", () => {
  it("shows who changed which value", async () => {
    const entry: LogEntry = {
      id: 1,
      at: "2026-12-03T10:00:00Z",
      user: "Erika Einkauf",
      label: "Wert korrigiert",
      subject: "Erste AG, Fracht",
      changes: [{ field: "Wert", before: "–", after: "420.00" }],
    };
    stubApi(
      routes(["approver"], {
        "/api/tenders/1": [404, { detail: "x" }],
        "/api/tenders/1/audit": [200, [entry]],
      }),
    );
    renderApp("/protokoll");

    expect(await screen.findByText("Wert: – → 420.00")).toBeInTheDocument();
    expect(screen.getByText("Erika Einkauf")).toBeInTheDocument();
  });
});
