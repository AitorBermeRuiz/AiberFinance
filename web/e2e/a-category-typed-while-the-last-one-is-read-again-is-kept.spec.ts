import { expect, test } from "@playwright/test";
import { openSettings } from "./service.ts";

test("a category typed while the one just added is read again is not wiped", async ({
  page,
}, testInfo) => {
  // Every spec, screen size and run shares one store: names only this run has.
  const run = `${testInfo.project.name} ${crypto.randomUUID().replace(/[^a-f]/g, "")}`;
  const first = `Fianza dejada ${run}`;
  const next = `Fianza cobrada ${run}`;
  const form = page.getByRole("form", { name: "Nueva categoría" });
  const status = page.getByRole("status");

  await page.goto("/");
  await openSettings(page, "Categorías");
  await expect(page.getByRole("list", { name: "Categorías de gasto" })).toContainText("Otros");

  // The read that follows the add is held until the next category has been typed: a person
  // typing fast after the status shows must not lose it when the list arrives.
  let release = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/categories", async (route) => {
    if (route.request().method() === "GET") await held;
    await route.fallback();
  });

  await form.getByLabel("Nombre").fill(first);
  await form.getByLabel("Descripción").fill("La fianza que dejo al alquilar.");
  await form.getByLabel("No cuenta en ningún total").check();
  await form.getByRole("button", { name: "Añadir categoría" }).click();
  await expect(status.filter({ hasText: `Añadida la categoría «${first}».` })).toBeVisible();

  await form.getByLabel("Nombre").fill(next);
  await form.getByLabel("Tipo").selectOption("Ingreso");
  await form.getByLabel("Descripción").fill("La fianza que me devuelven.");
  await form.getByLabel("No cuenta en ningún total").check();
  release();
  await expect(page.getByRole("list", { name: "Categorías de gasto" })).toContainText(first);

  await expect(form.getByLabel("Nombre")).toHaveValue(next);
  await form.getByRole("button", { name: "Añadir categoría" }).click();
  await expect(status.filter({ hasText: `Añadida la categoría «${next}».` })).toBeVisible();
  await expect(page.getByRole("list", { name: "Categorías de ingresos" })).toContainText(next);
});
