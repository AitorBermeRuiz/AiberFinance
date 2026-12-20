import type { APIRequestContext } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { openInbox, openSettings } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// The 28th of this month in Madrid, as the notice writes it: the Recurring screen shows this month.
const dueDay = `${new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" })
  .format(NOW)
  .slice(0, 8)}28`;

/** Captures the made-up advance notice of a direct debit, in the shape Openbank sends. */
async function announce(request: APIRequestContext, issuer: string, paid: string) {
  const answer = await request.post("/api/capture/notices", {
    data: {
      source: "openbank",
      raw_text: `Te informamos de que recibirás un cargo por importe de ${paid} EUR de ${issuer} en tu cuenta acabada en  ***0000 el día ${dueDay}. +info: 900 000 000 o 910 000 000`,
    },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "advance_notice" });
}

test("an advance notice no payment expects asks in the Inbox, and «Sí» announces the payment", async ({
  page,
  request,
}, testInfo) => {
  const issuer = "TALLER EJEMPLO S.A.";
  await announce(request, issuer, "87,43");

  await openInbox(page);
  const card = page.getByRole("listitem", { name: new RegExp(`de ${issuer} el día 28`) });
  await expect(card).toContainText(`Openbank anuncia un cargo de 87,43 € de ${issuer}`);
  await page.screenshot({ path: screenshot(testInfo, "inbox-advance-notice"), fullPage: true });
  await card.getByRole("button", { name: "Sí" }).click();
  await card.getByLabel("Categoría").selectOption("Otros");
  await card.getByLabel("Frecuencia").selectOption("Cada mes");
  await card.getByRole("button", { name: "Guardar" }).click();

  await expect(card).toHaveCount(0);
  await expect(
    page.getByRole("status").filter({ hasText: "Marcado el pago recurrente" }),
  ).toBeVisible();
  await openSettings(page, "Recurrentes");
  const payments = page.getByRole("list", { name: "Pagos recurrentes" }).getByRole("listitem");
  await expect(payments.filter({ hasText: issuer })).toContainText(
    "Anunciado por el banco · día 28 · 87,43 €",
  );
  await page.screenshot({ path: screenshot(testInfo, "recurring-announced"), fullPage: true });
});

test("an ignored advance notice leaves the Inbox, and undo brings its card back", async ({
  page,
  request,
}) => {
  const issuer = "GARAJE EJEMPLO S.A.";
  await announce(request, issuer, "13,21");

  await openInbox(page);
  const card = page.getByRole("listitem", { name: new RegExp(`de ${issuer} el día 28`) });
  await card.getByRole("button", { name: "Ignorar" }).click();

  await expect(card).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Ignorado el aviso" })).toBeVisible();
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(card).toHaveCount(1);
});
