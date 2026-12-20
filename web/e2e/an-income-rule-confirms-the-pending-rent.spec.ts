import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox, openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("an income rule confirms the pending rent, and a refund rule is created", async ({
  page,
  request,
}, testInfo) => {
  const tenant = "Inquilina Ejemplo";
  // Bigger than a month of the demo's purchases together: the refund of none of them, alone or
  // split among a series.
  await captureNotice(request, `Has recibido un Bizum de 9.712,00  EUR de ${tenant} por Alquiler`);
  await openInbox(page);
  const pending = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: tenant });
  await expect(pending).toBeVisible();

  await openSettings(page, "Reglas");
  await page.getByLabel("Tipo de regla").selectOption("Ingreso");
  await page.getByLabel("Contacto").fill(tenant);
  await page.getByLabel("Categoría").selectOption("Rentas");
  await page.getByLabel("Origen").selectOption("Piso Ejemplo");
  await page.getByRole("button", { name: "Crear regla" }).click();

  const rent = `Todo pago de ${tenant} es Rentas de Piso Ejemplo`;
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Creada la regla «${rent}». Confirma 1 pendiente.` }),
  ).toBeVisible();
  const rules = page.getByRole("list", { name: "Reglas" }).getByRole("listitem");
  await expect(rules.filter({ hasText: rent })).toBeVisible();

  // A refund rule asks for the merchant whose expense it pays back, and no category.
  const friend = "Amiga Ejemplo";
  await page.getByLabel("Tipo de regla").selectOption("Reembolso");
  await expect(page.getByLabel("Categoría")).toHaveCount(0);
  await page.getByLabel("Contacto").fill(friend);
  await page.getByLabel("Importe exacto").fill("9,99");
  await page.getByLabel("Comercio del gasto que devuelve").fill("Gimnasio Ejemplo");
  await page.getByRole("button", { name: "Crear regla" }).click();
  const payback = `Todo pago de 9,99 € de ${friend} es el reembolso de tu último gasto en Gimnasio Ejemplo`;
  await expect(rules.filter({ hasText: payback })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "income-rules"), fullPage: true });

  await page.getByRole("button", { name: "Bandeja" }).click();
  await expect(page.getByRole("status").first()).not.toHaveText("Leyendo…");
  await expect(pending).toHaveCount(0);

  // Each rule is deleted from its row.
  await openSettings(page, "Reglas");
  for (const sentence of [rent, payback]) {
    await rules.filter({ hasText: sentence }).getByRole("button", { name: "Borrar" }).click();
    await expect(rules.filter({ hasText: sentence })).toHaveCount(0);
  }
});
