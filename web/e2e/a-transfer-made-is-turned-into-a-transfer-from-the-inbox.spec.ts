import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox, today } from "./service.ts";

// Today in Madrid as a transfer notice writes it ("08-12-2026").
const day = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  timeZone: "Europe/Madrid",
})
  .format(new Date())
  .replaceAll("/", "-");

// Every spec and screen size shares one store and may run at once. So each size sends an amount
// of its own, less than any other spec's payment, which then cannot land on it as a refund.
const SIZES = {
  iphone: { sent: "7,71", account: "CaixaBank" },
  mac: { sent: "7,63", account: "Efectivo" },
};

test("a transfer made, proposed in Otros, is turned into a transfer with the account chosen and appears once", async ({
  page,
  request,
}, testInfo) => {
  const size = SIZES[testInfo.project.name as keyof typeof SIZES];
  const pending = page.getByRole("list", { name: "Por revisar" }).getByRole("listitem");
  // Made-up notice in the exact shape Openbank sends; account **0000 is invented.
  await captureNotice(
    request,
    `Has realizado una transferencia inmediata por importe de ${size.sent} EUR desde tu cuenta **0000 el ${day} 00:00. +info: 91 0000000`,
  );

  await openInbox(page);
  // By its amount: a transfer names no merchant. Both sides would show it.
  const sent = pending.filter({ hasText: size.sent });
  await expect(sent).toContainText("Sin comercio");
  await expect(sent).toContainText("Otros");
  await sent.getByRole("button", { name: "Es un traspaso" }).click();
  // Every account but its own.
  const other = sent.getByLabel("Otra cuenta");
  await expect(other.getByRole("option")).toHaveText(["CaixaBank", "Efectivo", "Inversiones"]);
  await other.selectOption(size.account);
  await page.screenshot({ path: screenshot(testInfo, "inbox-choosing-transfer"), fullPage: true });
  await sent.getByRole("button", { name: "Guardar" }).click();

  await expect(
    page.getByRole("status").filter({
      hasText: `Traspaso a ${size.account}: Sin comercio ${size.sent} € del ${today} en Otros.`,
    }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Deshacer el último cambio" })).toBeVisible();
  // A transfer does not confirm: it still waits, now saying where the money went, and its
  // created side in the other account does not appear on its own.
  await openInbox(page);
  await expect(sent).toHaveCount(1);
  await expect(sent).toContainText(`Traspaso a ${size.account}`);
  // The proposal's reason no longer applies: it was Otros.
  await expect(sent).not.toContainText("va a Otros");
  await page.screenshot({ path: screenshot(testInfo, "inbox-transfer"), fullPage: true });

  // Not a transfer after all: a category turns it back into an expense, without its created side.
  await sent.getByRole("button", { name: "Cambiar categoría" }).click();
  await sent.getByLabel("Categoría").selectOption("Ocio");
  await sent.getByRole("button", { name: "Guardar y confirmar" }).click();

  await expect(
    page.getByRole("status").filter({
      hasText: `Confirmado Sin comercio ${size.sent} € del ${today} en Ocio; deja de ser un traspaso con ${size.account}.`,
    }),
  ).toBeVisible();
  await expect(sent).toHaveCount(0);
});
