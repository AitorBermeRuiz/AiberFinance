import { screenshot } from "./screenshot.ts";
import { captureNotice, capturePurchase, openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

// The merchant is named by a word its payment's memo names too: the payment is proposed to that
// expense and no other.
const WORD = "TRASTERO";

test("the inbox shows an expense with its proposed payment under it, what it has left and the month's totals", async ({
  page,
  request,
}, testInfo) => {
  const merchant = `${WORD} EJEMPLO ES`;
  await capturePurchase(request, merchant, "33,70");
  await captureNotice(
    request,
    `Has recibido un Bizum de 12,30  EUR de Ana López G. por Mi parte ${WORD}`,
  );

  await openInbox(page);

  const list = page.getByRole("list", { name: "Por revisar" });
  const expense = list
    .getByRole("listitem")
    .filter({ has: page.getByText(merchant, { exact: true }) });
  await expect(expense).toContainText("-33,70");
  const payment = expense.locator("xpath=following-sibling::li[1]");
  await expect(payment).toHaveClass(/under/);
  await expect(payment).toContainText("Ana López G.");
  await expect(payment).toContainText("Reembolso");
  const left = payment.locator("xpath=following-sibling::li[1]");
  await expect(left).toContainText("Le quedan por devolver");
  await expect(left).toContainText("21,40");
  // The month's figures arrive computed: what is shown is what the service sent.
  const totals = page.getByLabel(/Este mes/);
  await expect(totals).toContainText("Gastos del mes");
  await expect(totals).toContainText("Ingresos del mes");
  await expect(totals).toHaveText("Gastos del mes463,30 €Ingresos del mes352,05 €");
  await page.screenshot({ path: screenshot(testInfo, "inbox-by-expense"), fullPage: true });
});
