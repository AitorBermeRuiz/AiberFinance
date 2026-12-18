import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// The real summary, with the bank's figures and the statements' reach made up.
async function withBank(page: import("@playwright/test").Page, until: string, squared: boolean) {
  await page.route("/api/summary", async (route) => {
    const real = await (await route.fetch()).json();
    await route.fulfill({
      json: {
        ...real,
        squared,
        statements_until: until,
        balance_equations: [
          {
            account: "Openbank",
            bank_balance_cents: 2361,
            unsettled_cents: 41208,
            loaded_cents: 0,
            spent_cents: 0,
            left_cents: 340,
            system_balance_cents: -38507,
            holds: false,
          },
        ],
      },
    });
  });
}

test("the summary shows the bank's balance first, and opened, what is unsettled and the system's balance", async ({
  page,
}, testInfo) => {
  await withBank(page, "2026-10-27", false);
  await page.goto("/");

  const balance = page.getByRole("region", { name: "Saldo de Openbank" });
  await expect(balance).toContainText("En el banco 23,61");
  await balance.getByText("En el banco").click();
  await expect(balance.getByRole("list", { name: "Saldo entero de Openbank" })).toContainText(
    "412,08",
  );
  await expect(balance).toContainText("-385,07");
  await page.screenshot({ path: screenshot(testInfo, "summary-bank-balance"), fullPage: true });
});

test("the squared state and how far the statements reach show without opening, and opened lead to the Cuadre", async ({
  page,
}, testInfo) => {
  await withBank(page, "2026-10-27", false);
  await page.goto("/");

  const state = page.getByRole("region", { name: "Cuadre con el banco" });
  await expect(state).toContainText("Sin cuadrar · extractos hasta el 27/10");
  await state.getByText("Sin cuadrar").click();
  await expect(state.getByRole("list", { name: "Qué falta por cuenta y tarjeta" })).toContainText(
    "Openbank",
  );
  await page.screenshot({ path: screenshot(testInfo, "summary-squared-state"), fullPage: true });

  await state.getByRole("button", { name: "Ver el detalle en el Cuadre" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Cuadre" })).toBeVisible();
  // The month the Summary squared, not the Cuadre's own start at last month.
  const shown = (await (await page.request.get("/api/summary")).json()).reconciliation.month;
  await expect(page.getByLabel("Mes")).toHaveValue(shown);
});

test("a squared month reads Cuadrado, and what is left to review stays apart from it", async ({
  page,
}) => {
  await withBank(page, "2026-11-05", true);
  await page.goto("/");

  const state = page.getByRole("region", { name: "Cuadre con el banco" });
  await expect(state).toContainText("Cuadrado · extractos hasta el 5/11");
  await expect(state.getByText(/Por revisar, aparte del cuadre: \d+/)).toBeVisible();
  await expect(state.locator("summary")).not.toContainText("Por revisar");
});
