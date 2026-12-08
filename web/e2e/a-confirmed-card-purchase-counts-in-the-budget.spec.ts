import { join } from "node:path";
import { expect, type TestInfo, test } from "@playwright/test";

// Today in Madrid as the notice writes it ("08/12"): the budget shows this month only.
// en-GB, because es-ES drops the day's leading zero ("8/12") whatever 2-digit says.
const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(new Date());

test("a card purchase is pending in the inbox, is confirmed, and the budget counts it", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store and may run at once: each buys at its own merchant.
  const merchant = `SUPERMERCADO EJEMPLO ${testInfo.project.name.toUpperCase()}`;
  // Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
  const cardPurchase = `Openbank info: pago con tu tarjeta **0000 el ${today} 00:00 por 12,40 EUR en ${merchant}.`;
  // Through the page's origin, which forwards /api to the service as in production.
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: cardPurchase },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });

  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
  const row = page.getByRole("listitem").filter({ hasText: merchant });
  await expect(row).toContainText(/-12,40\s€/);
  await expect(row).toContainText("Otros");
  // The demo store's pending purchases wait beside it: more rows than the two sizes can add.
  expect(await page.getByRole("listitem").count()).toBeGreaterThan(2);
  await page.screenshot({ path: screenshot(testInfo, "inbox"), fullPage: true });

  await row.getByRole("button", { name: "Confirmar" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${merchant} 12,40` }),
  ).toBeVisible();
  await expect(row).toHaveCount(0);

  await page.getByRole("button", { name: "Presupuesto" }).click();

  await expect(page.getByRole("heading", { name: "Presupuesto" })).toBeVisible();
  const otros = page.getByRole("listitem").filter({ hasText: "Otros" });
  // The demo store spends nothing in Otros, so what it shows is this purchase. The other
  // screen size may have spent too, so the exact figure is the API tests' job.
  await expect(otros).toContainText(/\d,\d{2}\s€/);
  await expect(otros).not.toContainText("0,00 €");
  await page.screenshot({ path: screenshot(testInfo, "budget"), fullPage: true });
});

// From the test directory, not the cwd, so they always land in the git-ignored web/screenshots/.
function screenshot(testInfo: TestInfo, screen: string): string {
  return join(
    testInfo.project.testDir,
    "..",
    "screenshots",
    `${screen}-${testInfo.project.name}.png`,
  );
}
