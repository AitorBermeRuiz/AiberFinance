import { screenshot } from "./screenshot.ts";
import { captureNotice, capturePurchase, openInbox, todayAt } from "./service.ts";
import { expect, test } from "./test.ts";

// The Bizum fits both the bar and the grill.
const PRICES = { bar: "24,31", grill: "24,87", paid: "23,47" };

test("the AI's refund, beside the code's proposal, confirms the Bizum with one tap", async ({
  page,
  request,
}, testInfo) => {
  const bar = "BAR RONDA ES";
  const grill = "ASADOR RONDA ES";
  const memo = "ronda de copas";
  const barId = await capturePurchase(request, bar, PRICES.bar, "00:01");
  await capturePurchase(request, grill, PRICES.grill, "00:01");
  // The memo names both: the code proposes the latest, the grill; the demo AI, the bar.
  const bizumId = await captureNotice(
    request,
    `Has recibido un Bizum de ${PRICES.paid}  EUR de Luis Pérez M. por ${memo}`,
    todayAt("00:01"),
  );

  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: memo });
  await expect(row).toContainText(`Reembolso de ${grill}`);
  const alternative = row.getByRole("button", { name: "Reembolso, según la IA" });
  await expect(alternative).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-ai-refund"), fullPage: true });
  await alternative.click();

  await expect(row).toHaveCount(0);
  const movement = await (await request.get(`/api/movements/${bizumId}`)).json();
  expect(movement.status).toBe("confirmed");
  expect(movement.splits).toEqual([expect.objectContaining({ kind: "refund", refund_of: barId })]);
});
