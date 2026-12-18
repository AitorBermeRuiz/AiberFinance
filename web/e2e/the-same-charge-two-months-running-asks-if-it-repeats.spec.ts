import { type APIRequestContext, expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox } from "./service.ts";

// The 1st of the month before last and of last month, as a notice writes them ("01/10", "01/11"):
// a suggestion needs a recent pair. Their purchases have no statement line, which the
// Reconciliation spec would read in last month, so each test deletes them when it ends.
const firstOf = (monthsAgo: number) => {
  const month = new Date(`${new Date().toISOString().slice(0, 7)}-01T12:00:00Z`);
  month.setUTCMonth(month.getUTCMonth() - monthsAgo);
  return `01/${month.toISOString().slice(5, 7)}`;
};
const twoMonthsRunning = [firstOf(2), firstOf(1)];
const charged: number[] = [];

test.afterEach(async ({ request }) => {
  for (const id of charged.splice(0)) await request.delete(`/api/movements/${id}`);
});

/** Two charges of the same merchant and amount in two consecutive months. */
async function chargedTwoMonthsRunning(request: APIRequestContext, merchant: string, paid: string) {
  for (const day of twoMonthsRunning) {
    charged.push(
      await captureNotice(
        request,
        `Openbank info: pago con tu tarjeta **0000 el ${day} 09:00 por ${paid} EUR en ${merchant}.`,
      ),
    );
  }
}

// Every spec and screen size shares one store: each size has a merchant and amount of its own.
const MERCHANTS = { iphone: "PISCINA", mac: "SAUNA" } as const;
const AMOUNTS = {
  iphone: { yes: "17,42", no: "6,73" },
  mac: { yes: "19,64", no: "8,15" },
} as const;

test("«Sí» on «¿Se repite cada mes?» adds the monthly payment to the Recurring screen", async ({
  page,
  request,
}, testInfo) => {
  const size = testInfo.project.name as "iphone" | "mac";
  const merchant = `${MERCHANTS[size]} EJEMPLO ES`;
  await chargedTwoMonthsRunning(request, merchant, AMOUNTS[size].yes);

  await openInbox(page);
  const card = page.getByRole("listitem", {
    name: new RegExp(`¿Se repite cada mes\\? ${merchant}`),
  });
  await expect(card).toContainText(`${AMOUNTS[size].yes} €`);
  await card.getByRole("button", { name: "Sí" }).click();

  await expect(card).toHaveCount(0);
  await expect(
    page.getByRole("status").filter({ hasText: "Marcado el pago recurrente" }),
  ).toBeVisible();
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Recurrentes" })
    .click();
  const payments = page.getByRole("list", { name: "Pagos recurrentes" }).getByRole("listitem");
  await expect(payments.filter({ hasText: MERCHANTS[size] })).toContainText(
    `${AMOUNTS[size].yes} €`,
  );
});

test("«No» on «¿Se repite cada mes?» closes the card, and undo brings it back", async ({
  page,
  request,
}, testInfo) => {
  const size = testInfo.project.name as "iphone" | "mac";
  const merchant = `${MERCHANTS[size] === "SAUNA" ? "TERMAS" : "PADEL"} EJEMPLO ES`;
  await chargedTwoMonthsRunning(request, merchant, AMOUNTS[size].no);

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
