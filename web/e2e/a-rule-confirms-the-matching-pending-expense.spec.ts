import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox } from "./service.ts";

test("a rule confirms the matching pending expense, and is edited and deleted", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: the rule looks for a text only this
  // project's merchant has.
  const text = `REGLA ${testInfo.project.name.toUpperCase()}`;
  const merchant = `${text} EJEMPLO ES`;
  await capturePurchase(request, merchant, "6,30");
  await openInbox(page);
  const pending = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  await expect(pending).toBeVisible();

  await page.getByRole("button", { name: "Reglas" }).click();
  await page.getByLabel("Texto del comercio").fill(text);
  await page.getByLabel("Categoría").selectOption("Ocio");
  await page.getByLabel("Nombre a mostrar").fill("Regla Ejemplo");
  await page.getByRole("button", { name: "Crear regla" }).click();

  await expect(
    page.getByRole("status").filter({
      hasText: "Creada la regla «Todo gasto en Regla Ejemplo es Ocio». Confirma 1 pendiente.",
    }),
  ).toBeVisible();
  const rule = page
    .getByRole("list", { name: "Reglas" })
    .getByRole("listitem")
    .filter({
      hasText: `Busca «${text}» en el comercio`,
    });
  await expect(rule).toContainText("Todo gasto en Regla Ejemplo es Ocio");
  await page.screenshot({ path: screenshot(testInfo, "rules"), fullPage: true });

  await page.getByRole("button", { name: "Bandeja" }).click();
  await expect(page.getByRole("status").first()).not.toHaveText("Leyendo…");
  await expect(pending).toHaveCount(0);

  // Edited, it keeps what is left as it was and shows the amount; deleted, it is gone.
  await page.getByRole("button", { name: "Reglas" }).click();
  await rule.getByRole("button", { name: "Editar" }).click();
  await expect(page.getByLabel("Texto del comercio")).toHaveValue(text);
  await page.getByLabel("Importe exacto").fill("6,30");
  await page.getByRole("button", { name: "Guardar cambios" }).click();
  await expect(rule).toContainText("Todo gasto de 6,30 € en Regla Ejemplo es Ocio");

  await rule.getByRole("button", { name: "Borrar" }).click();
  await expect(
    page.getByRole("status").filter({
      hasText: "Borrada la regla «Todo gasto de 6,30 € en Regla Ejemplo es Ocio».",
    }),
  ).toBeVisible();
  await expect(rule).toHaveCount(0);
});
