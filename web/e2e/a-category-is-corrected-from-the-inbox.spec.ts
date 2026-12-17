import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { openInbox } from "./service.ts";

// Today in Madrid as the notice writes it ("08/12"); en-GB keeps the day's leading zero.
const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(new Date());

test("a corrected category confirms the purchase and is proposed for the next one there", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: this one buys at a merchant of its own, which
  // memory tells apart by its first two words.
  const merchant = `CORREGIR ${testInfo.project.name.toUpperCase()}`;
  const capture = async (where: string, amount: string) => {
    // Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
    const notice = `Openbank info: pago con tu tarjeta **0000 el ${today} 00:00 por ${amount} EUR en ${where}.`;
    const answer = await request.post("/api/capture/notices", {
      data: { source: "openbank", raw_text: notice },
      headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
    });
    expect(await answer.json()).toMatchObject({ status: "created" });
  };
  const pending = page.getByRole("list", { name: "Por revisar" }).getByRole("listitem");

  await capture(`${merchant} CIUDAD EJEMPLO ES`, "7,15");
  await openInbox(page);
  const first = pending.filter({ hasText: `${merchant} CIUDAD EJEMPLO ES` });
  await expect(first).toContainText("No se parece a nada confirmado: va a Otros.");

  await first.getByRole("button", { name: "Cambiar categoría" }).click();
  await first.getByLabel("Categoría").selectOption("Ocio");
  await first.getByLabel("Nota").fill("Cena de cumpleaños");
  await page.screenshot({ path: screenshot(testInfo, "inbox-correcting"), fullPage: true });
  await first.getByRole("button", { name: "Guardar y confirmar" }).click();

  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Confirmado ${merchant} CIUDAD EJEMPLO ES 7,15 € del ${today} en Ocio.` }),
  ).toBeVisible();
  await expect(first).toHaveCount(0);

  // The next purchase there, in another city, is proposed from memory and still pending.
  await capture(`${merchant} OTRA CIUDAD ES`, "9,80");
  await openInbox(page);
  const next = pending.filter({ hasText: `${merchant} OTRA CIUDAD ES` });
  await expect(next).toContainText(`La última vez en ${merchant} OTRA CIUDAD ES fue Ocio.`);
  await expect(next.getByRole("button", { name: "Confirmar" })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-memory"), fullPage: true });
});
