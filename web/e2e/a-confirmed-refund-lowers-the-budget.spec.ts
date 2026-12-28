import type { APIRequestContext } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox, todayAt } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// Today in Madrid as the notice writes it ("08/12"); en-GB keeps the day's leading zero.
const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(NOW);

// A payment pays back the latest expense its memo names: the purchase is bought at a demo merchant
// whose memory puts it in Hogar, at the day's last minute, so it is the latest one there.
const PURCHASE = {
  merchant: "MUEBLES EJEMPLO ES",
  category: "Hogar",
  time: "23:59",
  paid: "900,00",
  back: "300,00",
};

/** Post a made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card. */
async function capture(request: APIRequestContext, rawText: string) {
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: rawText },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });
}

/** What a category has spent this month, in cents, as the service computes it. */
async function spent(request: APIRequestContext, category: string): Promise<number> {
  const budget = await (await request.get("/api/budget")).json();
  return budget.categories.find((row: { category: string }) => row.category === category)
    .spent_cents;
}

test("a received Bizum is proposed as the refund of a purchase, confirmed, and lowers its category", async ({
  page,
  request,
}, testInfo) => {
  const memo = "Mi parte de los muebles"; // it names the merchant
  await capture(
    request,
    `Openbank info: pago con tu tarjeta **0000 el ${today} ${PURCHASE.time} por ${PURCHASE.paid} EUR en ${PURCHASE.merchant}.`,
  );
  // The demo spends nothing in Hogar this month: what it shows is this purchase.
  expect(await spent(request, PURCHASE.category)).toBe(90000);
  // It arrives the minute of the purchase: the purchase is the last expense before it.
  await captureNotice(
    request,
    `Has recibido un Bizum de ${PURCHASE.back}  EUR de Ana López G. por ${memo}`,
    todayAt(PURCHASE.time),
  );

  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: memo });
  await expect(row).toContainText("Reembolso");
  await expect(row).toContainText(`Reembolso de ${PURCHASE.merchant} del ${today}`);
  await page.screenshot({ path: screenshot(testInfo, "inbox-refund"), fullPage: true });

  await row.getByRole("button", { name: "Confirmar" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado Ana López G. ${PURCHASE.back}` }),
  ).toBeVisible();
  expect(await spent(request, PURCHASE.category)).toBe(90000 - 30000);

  await page.getByRole("button", { name: "Presupuesto" }).click();

  // The purchase itself still waits to be reviewed: 900,00 € less the 300,00 € paid back.
  await expect(page.getByRole("listitem").filter({ hasText: PURCHASE.category })).toHaveText(
    "Hogar600,00 € de 150,00 € · 54,00 € esperado600,00 € por revisar en 1 gasto pendienteMuebles, limpieza y cosas para la casa.En el año: 2.420,59 € de 1.800,00 €",
  );
  await page.screenshot({ path: screenshot(testInfo, "budget-after-refund"), fullPage: true });
});
