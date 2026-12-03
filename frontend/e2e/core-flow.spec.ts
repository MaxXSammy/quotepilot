import { expect, test, type Page } from "@playwright/test";

async function loginAs(page: Page, role: "Einkäufer" | "Freigeber") {
  await page.goto("/");
  await page.getByRole("button", { name: role, exact: true }).click();
  await expect(page.getByRole("heading", { name: "Übersicht" })).toBeVisible();
}

const nextStep = (page: Page) => page.getByRole("complementary", { name: "Nächster Schritt" });

// Runs first: it changes nothing, so the flow below starts from the sample data.
test("weights can be tried out without being saved", async ({ page }) => {
  await loginAs(page, "Einkäufer");
  await page.goto("/vergleich");
  const first = page.getByRole("region", { name: "Empfehlung" });
  await expect(first).toContainText("Alpentec AG");

  await page.getByText("Gewichte ausprobieren").click();
  await page.getByRole("slider", { name: "Gewicht Gesamtkosten" }).fill("100");
  await expect(first).toContainText("Veltrin Metall GmbH");
  await expect(page.getByText("Vorschau, nicht gespeichert.")).toBeVisible();

  await page.getByRole("button", { name: "Zurücksetzen" }).click();
  await expect(first).toContainText("Alpentec AG");
});

test("a visitor reaches an approval by following the next step", async ({ page }) => {
  await loginAs(page, "Einkäufer");

  await nextStep(page).getByRole("link", { name: "Werte prüfen" }).click();
  await page.getByLabel("Wert", { exact: true }).fill("190");
  await page.getByLabel("Grund (Pflicht)").fill("Beim Lieferanten telefonisch erfragt");
  await page.getByRole("button", { name: "Wert speichern" }).click();

  await nextStep(page).getByRole("link", { name: "Angebote vergleichen" }).click();
  await expect(page.getByRole("region", { name: "Empfehlung" })).toContainText("Alpentec AG");

  await nextStep(page).getByRole("link", { name: "Zur Entscheidung" }).click();
  await page.getByLabel("Gewähltes Angebot (nur bewertete)").selectOption({ index: 1 });
  await page.getByLabel("Begründung (Pflicht)").fill("Bestes Gesamtergebnis im Vergleich.");
  await page.getByRole("button", { name: "Entwurf speichern" }).click();
  await page.getByRole("button", { name: "Zur Freigabe einreichen" }).click();
  await expect(nextStep(page)).toContainText("als Freigeber anmelden");

  await page.getByRole("button", { name: "Abmelden" }).click();
  await loginAs(page, "Freigeber");
  await nextStep(page).getByRole("link", { name: "Prüfen und freigeben" }).click();
  await page.getByRole("button", { name: "Freigeben", exact: true }).click();
  await expect(nextStep(page)).toContainText("Freigegeben");
  await expect(page.getByRole("link", { name: "Als PDF exportieren" })).toBeVisible();

  await nextStep(page).getByRole("link", { name: "Zum Protokoll" }).click();
  await expect(page.getByRole("cell", { name: /Freigegeben/ }).first()).toBeVisible();
});

test.describe("on a phone", () => {
  test.use({ viewport: { width: 375, height: 812 } });

  test("every view fits the screen and the whole menu is visible", async ({ page }) => {
    await loginAs(page, "Einkäufer");
    const menu = page.getByRole("navigation", { name: "Hauptmenü" });
    for (const name of ["Übersicht", "Ausschreibung", "Prüfen", "Vergleich", "Freigabe", "Protokoll"]) {
      await menu.getByRole("link", { name, exact: true }).click();
      await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
      await expect(page.getByRole("status", { name: "Lädt" })).toHaveCount(0);
      for (const link of await menu.getByRole("link").all()) {
        await expect(link).toBeInViewport({ ratio: 1 });
      }
      const width = await page.evaluate(() => document.documentElement.scrollWidth);
      expect(width, name).toBeLessThanOrEqual(375);
      await page.evaluate(() => window.scrollTo(0, 0));
    }
  });
});
