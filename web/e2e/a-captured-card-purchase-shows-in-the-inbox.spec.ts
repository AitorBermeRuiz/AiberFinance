import { join } from "node:path";
import { expect, test } from "@playwright/test";

// Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
const cardPurchase =
  "Openbank info: pago con tu tarjeta **0000 el 03/11 13:45 por 12,40 EUR en " +
  "SUPERMERCADO EJEMPLO ES.";

test("a captured card purchase shows in the inbox, pending in Otros", async ({
  page,
  request,
}, testInfo) => {
  // Through the page's origin, which forwards /api to the service as in production.
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: cardPurchase, received_at: "2026-11-05T13:00:00+01:00" },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });

  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
  // Both screen sizes share one store, so the notice may be there twice.
  const row = page.getByRole("listitem").filter({ hasText: "SUPERMERCADO EJEMPLO ES" }).first();
  await expect(row).toContainText(/-12,40\s€/);
  await expect(row).toContainText("2026-11-03");
  await expect(row).toContainText("Otros");

  // From the test directory, not the cwd, so they always land in the git-ignored web/screenshots/.
  const path = join(
    testInfo.project.testDir,
    "..",
    "screenshots",
    `inbox-${testInfo.project.name}.png`,
  );
  await page.screenshot({ path, fullPage: true });
});
