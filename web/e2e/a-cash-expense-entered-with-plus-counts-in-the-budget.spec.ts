import type { APIRequestContext } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

// A category no other spec takes money out of: the check below holds only while nothing
// lowers it, and a rule or a correction moves a pending purchase out of Otros.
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
  // Both screen sizes share one store and may run at once: each enters its own memo, and the
  // budget is checked for at least this expense, whatever the other one adds.
  const memo = `Mercadillo ${testInfo.project.name}`;
  const before = await spent(request);

  await page.goto("/");
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();

  await expect(page.getByRole("heading", { name: "Apuntar un movimiento" })).toBeVisible();
  const account = page.getByLabel("Cuenta");
  await expect(account).toHaveValue("Efectivo");
  // Inversiones only moves by transfers: it is never offered.
  await expect(account.locator("option")).toHaveText(["Openbank", "CaixaBank", "Efectivo"]);
  await page.getByLabel("Importe").fill("8,25");
  await page.getByLabel("Concepto").fill(memo);
  await page.getByLabel("Categoría").selectOption(CATEGORY);
  await page.screenshot({ path: screenshot(testInfo, "new-movement"), fullPage: true });
  await page.getByRole("button", { name: "Apuntar", exact: true }).click();

  await expect(
    page
      .getByRole("status")
      // Intl writes a no-break space before the euro sign.
      .filter({ hasText: /Apuntado en Efectivo: -8,25\s€, confirmado en Formación\./ }),
  ).toBeVisible();
  expect(await spent(request)).toBeGreaterThanOrEqual(before + 825);

  await page.getByRole("button", { name: "Presupuesto" }).click();

  const row = page.getByRole("listitem").filter({ hasText: CATEGORY });
  await expect(row).toContainText(/\d,\d{2}\s€/);
  await expect(row.locator(".amount")).not.toHaveText(/^0,00\s€/);
  await page.screenshot({ path: screenshot(testInfo, "budget-after-entry"), fullPage: true });
});
