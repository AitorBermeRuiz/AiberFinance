import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

test("a card is added without its digits showing, and an edited opening balance is undone", async ({
  page,
}, testInfo) => {
  // Every spec and screen size shares one store: the card is this project's.
  const mine = testInfo.project.name === "iphone";
  const name = `Tarjeta ${testInfo.project.name}`;
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuentas y tarjetas" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Cuentas y tarjetas" })).toBeVisible();
  const openbank = page.getByRole("region", { name: "Openbank" });
  await expect(openbank).toContainText("Saldo");

  // A second credit card: it is listed under its account, its digits only said to be saved.
  const form = page.getByRole("form", { name: "Nueva tarjeta" });
  await form.getByLabel("Cuenta de la tarjeta").selectOption({ label: "Openbank" });
  await form.getByLabel("Tipo de tarjeta").selectOption("credit");
  await form.getByLabel("Nombre de la tarjeta").fill(name);
  await form.getByLabel("Últimas cuatro cifras").fill(mine ? "4821" : "4822");
  await form.getByLabel("Empieza el").fill("2026-11-01");
  await form.getByLabel("Importe sin liquidar al empezar").fill("86,47");
  await form.getByRole("button", { name: "Añadir tarjeta" }).click();
  const added = openbank.getByRole("listitem").filter({ hasText: name });
  await expect(added).toContainText("•••• guardadas");
  await expect(added).toContainText("86,47");
  await expect(page.locator("body")).not.toContainText(mine ? "4821" : "4822");
  await page.screenshot({ path: screenshot(testInfo, "accounts-card-added"), fullPage: true });

  // An account of its own, so that the two sizes never edit the same figures: its opening balance
  // edited and put back by undo.
  const account = `Cuenta ${testInfo.project.name}`;
  const adding = page.getByRole("form", { name: "Nueva cuenta" });
  await adding.getByLabel("Nombre de la cuenta").fill(account);
  await adding.getByLabel("Tipo de cuenta").selectOption("cash");
  await adding.getByLabel("Empieza el").fill("2026-11-01");
  await adding.getByLabel("Saldo inicial").fill("10,00");
  await adding.getByRole("button", { name: "Añadir cuenta" }).click();
  const cash = page.getByRole("region", { name: account, exact: true });
  const opening = cash.getByRole("listitem").filter({ hasText: "Saldo inicial" });
  await expect(opening).toContainText("10,00");
  const before = await opening.textContent();
  await cash.getByRole("button", { name: `Editar ${account}` }).click();
  const edit = page.getByRole("form", { name: "Editar cuenta" });
  await edit.getByLabel("Saldo inicial").fill("61,23");
  await edit.getByRole("button", { name: "Guardar cuenta" }).click();
  await expect(opening).toContainText("61,23");
  await page.screenshot({ path: screenshot(testInfo, "accounts-opening-edited"), fullPage: true });
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(opening).toHaveText(before ?? "");
});
