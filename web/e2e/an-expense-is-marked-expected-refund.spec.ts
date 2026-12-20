import type { APIRequestContext } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { openInbox } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// Today in Madrid as the notice writes it ("08/12"); en-GB keeps the day's leading zero.
const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(NOW);

// Every spec and screen size shares one store and may run at once. So each size buys at a
// merchant of its own for less than any other spec's payment, which then cannot land on it, and
// is owed an amount of its own, which only its own payment equals.
const SIZES = {
  iphone: { paid: "18,00", owed: "9,00" },
  mac: { paid: "16,00", owed: "8,00" },
};

/** Post a made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card. */
async function capture(request: APIRequestContext, rawText: string) {
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: rawText },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });
}

test("an expense marked expected refund says what is owed until a payment of that amount pays it back", async ({
  page,
  request,
}, testInfo) => {
  const size = SIZES[testInfo.project.name as keyof typeof SIZES];
  const merchant = `COBRAR ${testInfo.project.name.toUpperCase()} ES`;
  const memo = `Mi mitad ${testInfo.project.name}`;
  const pending = page.getByRole("list", { name: "Por revisar" }).getByRole("listitem");
  await capture(
    request,
    `Openbank info: pago con tu tarjeta **0000 el ${today} 00:00 por ${size.paid} EUR en ${merchant}.`,
  );

  await openInbox(page);
  // By its name alone: the payment's reason will name this merchant too.
  const expense = pending.filter({ has: page.getByText(merchant, { exact: true }) });
  await expense.getByRole("button", { name: "Por cobrar" }).click();
  await page.screenshot({ path: screenshot(testInfo, "inbox-marking"), fullPage: true });
  // Nothing expected back is no mark: the form says so before anything is sent.
  const other = expense.getByLabel("Otro importe");
  await other.fill("0");
  await expense.getByRole("button", { name: "Guardar" }).click();
  await expect(other).toHaveJSProperty("validationMessage", "Escribe un importe mayor que cero.");
  // A refused amount stays typed, to correct it rather than type it again.
  await other.fill("99,00");
  await expense.getByRole("button", { name: "Guardar" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `No puedes esperar más de lo que costó: ${size.paid} €.` }),
  ).toBeVisible();
  await expect(other).toHaveValue("99,00");
  await expense.getByRole("button", { name: "1/2" }).click();

  await expect(
    page.getByRole("status").filter({
      hasText: `Por cobrar ${size.owed} € de ${merchant} ${size.paid} € del ${today} en Otros.`,
    }),
  ).toBeVisible();
  // Marking does not confirm: the expense still waits, now saying what is owed.
  await expect(expense).toContainText(new RegExp(`Por cobrar: ${size.owed}\\s€`));
  await expect(expense.getByRole("button", { name: "Confirmar" })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-expected-refund"), fullPage: true });

  await capture(request, `Has recibido un Bizum de ${size.owed}  EUR de Ana López G. por ${memo}`);
  await openInbox(page);

  await expect(pending.filter({ hasText: memo })).toContainText(
    `Reembolso de ${merchant} del ${today}: estaba por cobrar y le faltaba justo este importe.`,
  );
  // Collected: the mark clears by itself.
  await expect(expense).toBeVisible();
  await expect(expense).not.toContainText("Por cobrar:");
  await page.screenshot({ path: screenshot(testInfo, "inbox-refund-collected"), fullPage: true });
});
