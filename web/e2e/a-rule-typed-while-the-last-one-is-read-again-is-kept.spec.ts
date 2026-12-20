import { expect, test } from "@playwright/test";
import { openSettings } from "./service.ts";

test("a rule typed while the one just created is read again is not wiped", async ({
  page,
}, testInfo) => {
  // Every spec and screen size shares one store: texts only this run's rules have.
  const run =
    `${testInfo.project.name} ${crypto.randomUUID().replace(/[^a-f]/g, "")}`.toUpperCase();
  const first = `PRIMERA TIENDA ${run}`;
  const next = `SEGUNDA TIENDA ${run}`;
  const form = page.getByRole("form", { name: "Nueva regla" });
  const rules = page.getByRole("list", { name: "Reglas" });

  await page.goto("/");
  await openSettings(page, "Reglas");
  await expect(form).toBeVisible();

  // The read that follows the create is held until the next rule has been typed: a person
  // typing fast after the status shows must not lose it when the list arrives.
  let release = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/rules", async (route) => {
    if (route.request().method() === "GET") await held;
    await route.fallback();
  });

  await form.getByLabel("Texto del comercio").fill(first);
  await form.getByLabel("Categoría").selectOption("Ocio");
  await form.getByRole("button", { name: "Crear regla" }).click();
  await expect(page.getByRole("status")).toContainText(first);

  await form.getByLabel("Texto del comercio").fill(next);
  await form.getByLabel("Categoría").selectOption("Ocio");
  release();
  await expect(rules).toContainText(first);

  await expect(form.getByLabel("Texto del comercio")).toHaveValue(next);
  await form.getByRole("button", { name: "Crear regla" }).click();
  const mine = rules.getByRole("listitem").filter({ hasText: run });
  await expect(mine).toHaveCount(2);

  // Gone, so the store keeps no rule of this run.
  for (const text of [first, next]) {
    await rules
      .getByRole("listitem")
      .filter({ hasText: text })
      .getByRole("button", { name: "Borrar" })
      .click();
    await expect(rules.getByRole("listitem").filter({ hasText: text })).toHaveCount(0);
  }
});
