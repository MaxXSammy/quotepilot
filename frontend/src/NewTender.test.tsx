import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { config, renderApp, session, stubApi, type Reply } from "./test/helpers";

const routes = (demo: boolean, extra: Record<string, Reply> = {}): Record<string, Reply> => ({
  "/api/auth/me": [200, session(["buyer"])],
  "/api/config": config(demo),
  "/api/tenders": [200, []],
  ...extra,
});

describe("new tender", () => {
  it("is not offered in the demo", async () => {
    stubApi(routes(true));
    renderApp("/ausschreibung/neu");

    expect(await screen.findByText(/nicht in der öffentlichen Demo/)).toBeInTheDocument();
    expect(screen.queryByRole("form", { name: "Neue Ausschreibung" })).not.toBeInTheDocument();
  });

  it("sends positions and rates as entered", async () => {
    const fetchMock = stubApi(routes(false));
    renderApp("/ausschreibung/neu");
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Titel"), "Dichtungen 2027");
    await user.type(screen.getByLabelText("Artikel 1"), "Dichtung");
    await user.type(screen.getByLabelText("Bedarf 1"), "500");
    await user.type(screen.getByLabelText("CHF"), "0,9412");
    await user.click(screen.getByRole("button", { name: "Ausschreibung anlegen" }));

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, options]) => options?.method === "POST")).toBe(true),
    );
    const [url, options] = fetchMock.mock.calls.find(([, o]) => o?.method === "POST")!;
    expect(url).toBe("/api/tenders");
    const body = JSON.parse(options!.body as string);
    expect(body.positions).toEqual([{ article: "Dichtung", quantity: 500, unit: "Stk" }]);
    expect(body.fx_rates).toHaveLength(1);
    expect(body.fx_rates[0]).toMatchObject({ currency: "CHF", rate: "0.9412" });
  });

  it("blocks the same article twice", async () => {
    stubApi(routes(false));
    renderApp("/ausschreibung/neu");
    const user = userEvent.setup();

    await user.type(await screen.findByLabelText("Artikel 1"), "Dichtung");
    await user.click(screen.getByRole("button", { name: "Position hinzufügen" }));
    await user.type(screen.getByLabelText("Artikel 2"), "dichtung");

    expect(screen.getByRole("alert")).toHaveTextContent("nur einmal");
    expect(screen.getByRole("button", { name: "Ausschreibung anlegen" })).toBeDisabled();
  });
});
