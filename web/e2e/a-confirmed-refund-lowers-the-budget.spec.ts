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

// Every spec and screen size shares one store and may run at once, and a payment pays back the
// latest expense it fits. So each size buys at a demo merchant whose memory puts it in a category
// no other spec adds to, and its payment can only land on its own purchase: the iPhone's is the
// latest of the day, and the Mac's payment is bigger than the iPhone's whole purchase.
const SIZES = {
  iphone: {
    merchant: "MUEBLES EJEMPLO IPHONE ES",
    category: "Hogar",
    time: "23:59",
    paid: "900,00",
    back: "300,00",
    backCents: 30000,
  },
  mac: {
    merchant: "MODA EJEMPLO MAC ES",
    category: "Ropa",
    time: "23:58",
    paid: "2100,00",
    back: "950,00",
    backCents: 95000,
  },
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
  const size = SIZES[testInfo.project.name as keyof typeof SIZES];
  const memo = `Mi parte ${testInfo.project.name}`;
  await capture(
    request,
    `Openbank info: pago con tu tarjeta **0000 el ${today} ${size.time} por ${size.paid} EUR en ${size.merchant}.`,
  );
  const before = await spent(request, size.category);
  // It arrives the minute of the purchase: the purchase is the last expense before it.
  await captureNotice(
    request,
    `Has recibido un Bizum de ${size.back}  EUR de Ana López G. por ${memo}`,
    todayAt(size.time),
  );

  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: memo });
  await expect(row).toContainText("Reembolso");
  await expect(row).toContainText(`Reembolso de ${size.merchant} del ${today}`);
  await page.screenshot({ path: screenshot(testInfo, "inbox-refund"), fullPage: true });

  await row.getByRole("button", { name: "Confirmar" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado Ana López G. ${size.back}` }),
  ).toBeVisible();
  // Other specs may take money back from this category too, never add to it: at least this
  // refund is off what it spent.
  expect(await spent(request, size.category)).toBeLessThanOrEqual(before - size.backCents);

  await page.getByRole("button", { name: "Presupuesto" }).click();

  await expect(page.getByRole("listitem").filter({ hasText: size.category })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "budget-after-refund"), fullPage: true });
});
