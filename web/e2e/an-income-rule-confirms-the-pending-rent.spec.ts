import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox } from "./service.ts";

test("an income rule confirms the pending rent, and a refund rule is created", async ({
  page,
  request,
}, testInfo) => {
  // Every spec, screen size and run shares one store: a tenant and a friend only this project's
  // run has, so the rules a failed run left behind never meet them. Letters only: the capture
  // trims numbers from a contact.
  const run = `${testInfo.project.name} ${crypto.randomUUID().replace(/[^a-f]/g, "")}`;
  const tenant = `Inquilina Ejemplo ${run}`;
  // A pending payment is searched again whenever an expense arrives: one bigger than all the other
  // specs' purchases together is the refund of none of them, alone or split among a series, so it
  // never takes room another spec counts on.
  await captureNotice(request, `Has recibido un Bizum de 9.712,00  EUR de ${tenant} por Alquiler`);
  await openInbox(page);
  const pending = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: tenant });
  await expect(pending).toBeVisible();

  await page.getByRole("button", { name: "Reglas" }).click();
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
  const friend = `Amiga Ejemplo ${run}`;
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

  // Gone, so the store keeps no rule of this run.
  await page.getByRole("button", { name: "Reglas" }).click();
  for (const sentence of [rent, payback]) {
    await rules.filter({ hasText: sentence }).getByRole("button", { name: "Borrar" }).click();
    await expect(rules.filter({ hasText: sentence })).toHaveCount(0);
  }
});
