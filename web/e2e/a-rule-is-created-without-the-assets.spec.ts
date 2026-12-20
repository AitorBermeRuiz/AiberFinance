import { expect, test } from "@playwright/test";
import { openSettings } from "./service.ts";

test("when the assets cannot be read an expense rule is still created, and Origen offers none", async ({
  page,
}, testInfo) => {
  // Every spec and screen size shares one store: a text only this project's rule has.
  const text = `SIN ORIGENES ${testInfo.project.name.toUpperCase()}`;
  await page.route("**/api/assets", (route) => route.fulfill({ status: 500 }));
  await page.goto("/");
  await openSettings(page, "Reglas");
  await expect(
    page.getByRole("status").filter({ hasText: "No se han podido leer los orígenes." }),
  ).toBeVisible();

  await page.getByLabel("Tipo de regla").selectOption("Ingreso");
  await expect(page.getByLabel("Origen").getByRole("option")).toHaveText(["Sin origen"]);
  await page.getByLabel("Tipo de regla").selectOption("Gasto");
  await page.getByLabel("Texto del comercio").fill(text);
  await page.getByLabel("Categoría").selectOption("Ocio");
  await page.getByRole("button", { name: "Crear regla" }).click();

  const rule = page
    .getByRole("list", { name: "Reglas" })
    .getByRole("listitem")
    .filter({ hasText: `Todo gasto en ${text} es Ocio` });
  await expect(rule).toBeVisible();
  // Gone, so another run starts without it.
  await rule.getByRole("button", { name: "Borrar" }).click();
  await expect(rule).toHaveCount(0);
});
