import type { APIRequestContext } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox, openSettings } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// The 1st of the month before last and of last month, as a notice writes them ("01/10", "01/11"):
// a suggestion needs a recent pair.
const firstOf = (monthsAgo: number) => {
  const month = new Date(`${NOW.toISOString().slice(0, 7)}-01T12:00:00Z`);
  month.setUTCMonth(month.getUTCMonth() - monthsAgo);
  return `01/${month.toISOString().slice(5, 7)}`;
};
const twoMonthsRunning = [firstOf(2), firstOf(1)];

/** Two charges of the same merchant and amount in two consecutive months. */
async function chargedTwoMonthsRunning(request: APIRequestContext, merchant: string, paid: string) {
  for (const day of twoMonthsRunning) {
    await captureNotice(
      request,
      `Openbank info: pago con tu tarjeta **0000 el ${day} 09:00 por ${paid} EUR en ${merchant}.`,
    );
  }
}

test("«Sí» on «¿Se repite cada mes?» adds the monthly payment to the Recurring screen", async ({
  page,
  request,
}) => {
  const merchant = "PISCINA EJEMPLO ES";
  await chargedTwoMonthsRunning(request, merchant, "17,42");

  await openInbox(page);
  const card = page.getByRole("listitem", {
    name: new RegExp(`¿Se repite cada mes\\? ${merchant}`),
  });
  await expect(card).toContainText("17,42 €");
  await card.getByRole("button", { name: "Sí" }).click();

  await expect(card).toHaveCount(0);
  await expect(
    page.getByRole("status").filter({ hasText: "Marcado el pago recurrente" }),
  ).toBeVisible();
  await openSettings(page, "Recurrentes");
  const payments = page.getByRole("list", { name: "Pagos recurrentes" }).getByRole("listitem");
  await expect(payments.filter({ hasText: "PISCINA" })).toContainText("17,42 €");
});

test("«No» on «¿Se repite cada mes?» closes the card, and undo brings it back", async ({
  page,
  request,
}, testInfo) => {
  const merchant = "PADEL EJEMPLO ES";
  await chargedTwoMonthsRunning(request, merchant, "6,73");

  await openInbox(page);
  const card = page.getByRole("listitem", {
    name: new RegExp(`¿Se repite cada mes\\? ${merchant}`),
  });
  await expect(card).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-repeat-suggestion"), fullPage: true });
  await card.getByRole("button", { name: "No" }).click();

  await expect(card).toHaveCount(0);
  await page.screenshot({
    path: screenshot(testInfo, "inbox-repeat-suggestion-answered"),
    fullPage: true,
  });
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(card).toHaveCount(1);
});
