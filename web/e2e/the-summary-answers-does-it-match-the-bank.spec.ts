import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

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

  const bank = page.getByRole("region", { name: "En el banco" });
  await expect(bank).toContainText("Openbank23,61");
  await bank.getByText("Openbank", { exact: true }).click();
  const whole = bank.getByRole("list", { name: "Saldo entero de Openbank" });
  await expect(whole).toBeVisible();
  await expect(whole).toContainText("412,08");
  await expect(whole).toContainText("-385,07");
  await page.screenshot({ path: screenshot(testInfo, "summary-bank-balance"), fullPage: true });
});

test("the squared state, how far the statements reach and what is missing show at rest, and lead to the Cuadre", async ({
  page,
}, testInfo) => {
  await withBank(page, "2026-10-27", false);
  await page.goto("/");

  const state = page.getByRole("button", { name: /^Sin cuadrar/ });
  await expect(state).toContainText("Extractos hasta el 27 oct");
  await expect(state).toContainText(/\d+ movimientos sin línea/);
  await page.screenshot({ path: screenshot(testInfo, "summary-squared-state"), fullPage: true });

  await state.click();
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

  const state = page.getByRole("button", { name: /^Cuadrado/ });
  await expect(state).toContainText("Extractos hasta el 5 nov");
  await expect(state).not.toContainText(/revisar|pendiente/i);
});
