import type { APIRequestContext } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { euros } from "./service.ts";
import { expect, test } from "./test.ts";

// Not Otros, where the demo's pending purchases wait: an expense entered by hand is confirmed in
// the category chosen, and counts there at once.
const CATEGORY = "Formación";

/** What CATEGORY has spent this month, in cents, as the service computes it. */
async function spent(request: APIRequestContext): Promise<number> {
  const budget = await (await request.get("/api/budget")).json();
  return budget.categories.find((row: { category: string }) => row.category === CATEGORY)
    .spent_cents;
}

test('a cash expense entered with "+" is counted in the budget', async ({
  page,
  request,
}, testInfo) => {
  // The demo's Formación this month: 61,16 €.
  expect(await spent(request)).toBe(6116);

  await page.goto("/");
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();

  await expect(page.getByRole("heading", { name: "Apuntar un movimiento" })).toBeVisible();
  const account = page.getByLabel("Cuenta");
  await expect(account).toHaveValue("Efectivo");
  // Inversiones only moves by transfers: it is never offered.
  await expect(account.locator("option")).toHaveText(["Openbank", "CaixaBank", "Efectivo"]);
  await page.getByLabel("Importe").fill("8,25");
  await page.getByLabel("Concepto").fill("Mercadillo");
  await page.getByLabel("Categoría").selectOption(CATEGORY);
  await page.screenshot({ path: screenshot(testInfo, "new-movement"), fullPage: true });
  await page.getByRole("button", { name: "Apuntar", exact: true }).click();

  await expect(
    page
      .getByRole("status")
      // Intl writes a no-break space before the euro sign.
      .filter({ hasText: /Apuntado en Efectivo: -8,25\s€, confirmado en Formación\./ }),
  ).toBeVisible();
  expect(await spent(request)).toBe(6116 + 825);

  await page.getByRole("button", { name: "Presupuesto" }).click();

  const row = page.getByRole("listitem").filter({ hasText: CATEGORY });
  await expect(row).toContainText(/\d,\d{2}\s€/);
  await expect(row.locator(".amount")).toHaveText(`69,41 € de ${euros(6000)}`);
  await page.screenshot({ path: screenshot(testInfo, "budget-after-entry"), fullPage: true });
});
