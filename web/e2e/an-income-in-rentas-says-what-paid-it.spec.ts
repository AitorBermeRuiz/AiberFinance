import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox, openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("an origin is added and a Rentas income is confirmed with it", async ({
  page,
  request,
}, testInfo) => {
  // Every spec, screen size and run shares one store, and an origin is never removed: a name
  // and a contact only this run has. Letters only: the capture trims numbers from a contact.
  const run = `${testInfo.project.name} ${crypto.randomUUID().replace(/[^a-f]/g, "")}`;
  const origin = `Cuenta remunerada ${run}`;
  const payer = `Banco Ejemplo ${run}`;
  // Bigger than every other spec's purchases together, so no expense claims it as a refund.
  await captureNotice(request, `Has recibido un Bizum de 9.742,00  EUR de ${payer} por Intereses`);

  await page.goto("/");
  await openSettings(page, "Categorías");
  await page.getByLabel("Nuevo origen").fill(origin);
  await page.getByRole("button", { name: "Añadir origen" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: `Añadido el origen «${origin}».` }),
  ).toBeVisible();
  await expect(page.getByRole("list", { name: "Orígenes de Rentas" })).toContainText(origin);
  await page.screenshot({ path: screenshot(testInfo, "categories-origins"), fullPage: true });

  // A deposit that passes through the bank goes in a category that counts in no total: no cap.
  const deposit = `Fianza devuelta ${run}`;
  await page.getByLabel("Nombre").fill(deposit);
  await page.getByLabel("Descripción").fill("La fianza que paso al inquilino.");
  await page.getByLabel("No cuenta en ningún total").check();
  await expect(page.getByLabel("Tope mensual")).toHaveCount(0);
  await page.getByRole("button", { name: "Añadir categoría" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: `Añadida la categoría «${deposit}».` }),
  ).toBeVisible();
  // The status shows before the categories are read again; the form goes blank after them.
  await expect(page.getByLabel("Nombre")).toHaveValue("");

  // The deposit received through the bank: income that counts in no total.
  const received = `Fianza recibida ${run}`;
  await page.getByLabel("Nombre").fill(received);
  await page.getByLabel("Tipo").selectOption("Ingreso");
  await page.getByLabel("Descripción").fill("La fianza que paga el inquilino.");
  await page.getByLabel("No cuenta en ningún total").check();
  await page.getByRole("button", { name: "Añadir categoría" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: `Añadida la categoría «${received}».` }),
  ).toBeVisible();

  await openInbox(page);
  const pending = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: payer });
  await pending.getByRole("button", { name: "Es un ingreso" }).click();
  await pending.getByLabel("Categoría").selectOption("Rentas");
  await pending.getByLabel("Origen").selectOption(origin);
  await page.screenshot({ path: screenshot(testInfo, "inbox-rentas-origin"), fullPage: true });
  await pending.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(pending).toHaveCount(0);

  // The same payer again is proposed as Rentas from memory, without an asset: confirming it
  // asks for the asset (focused) instead of being refused.
  await captureNotice(
    request,
    `Has recibido un Bizum de 9.742,00  EUR de ${payer} por Intereses de nuevo`,
  );
  await openInbox(page);
  const again = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: payer });
  await again.getByRole("button", { name: "Confirmar", exact: true }).click();
  await expect(again.getByLabel("Origen")).toBeFocused();
  await again.getByLabel("Origen").selectOption(origin);
  await again.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(again).toHaveCount(0);

  await page.getByRole("button", { name: "Resumen", exact: true }).click();
  const income = page.getByRole("region", { name: "Ingresos por categoría" });
  await income.getByText("Ver cifras").click();
  await expect(income).toContainText(origin);
  await page.screenshot({ path: screenshot(testInfo, "summary-income-by-origin"), fullPage: true });
});
