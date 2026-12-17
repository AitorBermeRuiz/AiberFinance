import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, capturePurchase, openInbox, todayAt } from "./service.ts";

// Every spec and screen size shares one store and may run at once. Each size's bar and grill are
// its own and cost less than the 25,00 € Bizum of another spec, so it never lands on them; no
// other spec's purchase that the memo names has room for these Bizums.
const SIZES = {
  iphone: { bar: "24,31", grill: "24,87", paid: "23,47" },
  mac: { bar: "22,64", grill: "23,79", paid: "21,38" },
};

test("the AI's refund, beside the code's proposal, confirms the Bizum with one tap", async ({
  page,
  request,
}, testInfo) => {
  const size = SIZES[testInfo.project.name as keyof typeof SIZES];
  const name = testInfo.project.name.toUpperCase();
  const bar = `BAR ${name} ES`;
  const grill = `ASADOR ${name} ES`;
  // Not a substring of another spec's memo, which may also say «copas».
  const memo = `ronda de copas ${testInfo.project.name}`;
  const barId = await capturePurchase(request, bar, size.bar, "00:01");
  await capturePurchase(request, grill, size.grill, "00:01");
  // The memo names both: the code proposes the latest, the grill; the demo AI, the bar.
  const bizumId = await captureNotice(
    request,
    `Has recibido un Bizum de ${size.paid}  EUR de Luis Pérez M. por ${memo}`,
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
