import { screenshot } from "./screenshot.ts";
import { openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("a card is added without its digits showing, and an edited opening balance is undone", async ({
  page,
}, testInfo) => {
  const card = `Tarjeta ${testInfo.project.name}`;
  const digits = "4821";
  const account = "Efectivo";
  await page.goto("/");
  await openSettings(page, "Cuentas y tarjetas");
  await expect(page.getByRole("heading", { level: 1, name: "Cuentas y tarjetas" })).toBeVisible();
  const openbank = page.getByRole("region", { name: "Openbank" });
  await expect(openbank).toContainText("Saldo");

  // A debit card, listed under its account, its digits only said to be saved.
  const form = page.getByRole("form", { name: "Nueva tarjeta" });
  await form.getByLabel("Cuenta de la tarjeta").selectOption({ label: "Openbank" });
  await form.getByLabel("Tipo de tarjeta").selectOption("debit");
  await form.getByLabel("Nombre de la tarjeta").fill(card);
  await form.getByLabel("Últimas cuatro cifras").fill(digits);
  await form.getByLabel("Empieza el").fill("2026-11-01");
  await form.getByRole("button", { name: "Añadir tarjeta" }).click();
  const added = openbank.getByRole("listitem").filter({ hasText: card });
  await expect(added).toContainText("•••• guardadas");
  await expect(page.locator("body")).not.toContainText(digits);
  await page.screenshot({ path: screenshot(testInfo, "accounts-card-added"), fullPage: true });
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(added).toHaveCount(0);

  // An opening balance edited and put back by undo.
  const block = page.getByRole("region", { name: account, exact: true });
  const opening = block.getByRole("listitem").filter({ hasText: "Saldo inicial" });
  const before = await opening.textContent();
  await block.getByRole("button", { name: `Editar ${account}` }).click();
  const edit = page.getByRole("form", { name: "Editar cuenta" });
  await edit.getByLabel("Saldo inicial").fill("61,23");
  await edit.getByRole("button", { name: "Guardar cuenta" }).click();
  await expect(opening).toContainText("61,23");
  await page.screenshot({ path: screenshot(testInfo, "accounts-opening-edited"), fullPage: true });
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(opening).toHaveText(before ?? "");
});
