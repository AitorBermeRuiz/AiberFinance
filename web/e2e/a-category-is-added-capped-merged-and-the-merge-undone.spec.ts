import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

test("a category is added with its cap, its cap is changed, it is merged into Otros and the merge is undone", async ({
  page,
}, testInfo) => {
  // Every spec and screen size shares one store: the category is this project's own.
  const name = `Mascotas ${testInfo.project.name}`;
  const description = "Comida y veterinario.";
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const expenses = page.getByRole("list", { name: "Categorías de gasto" });
  const mine = expenses.getByRole("listitem").filter({ hasText: name });
  const status = page.getByRole("status");

  await page.goto("/");
  await nav.getByRole("button", { name: "Categorías" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Categorías" })).toBeVisible();

  // Added with its cap, it shows in the list.
  const form = page.getByRole("form", { name: "Nueva categoría" });
  await form.getByLabel("Nombre").fill(name);
  await form.getByLabel("Descripción").fill(description);
  await form.getByLabel("Tope mensual").fill("38,60");
  await form.getByRole("button", { name: "Añadir categoría" }).click();
  await expect(
    status.filter({ hasText: `Añadida la categoría «${name}» con un tope de 38,60 €.` }),
  ).toBeVisible();
  await expect(mine).toContainText("38,60");

  // Its description is on demand: on hover (Mac), and on a long press (iPhone).
  await expect(mine.getByTitle(description)).toBeVisible();
  if (testInfo.project.name === "iphone") {
    await mine.getByTitle(description).dispatchEvent("pointerdown", { pointerType: "touch" });
    await expect(page.getByRole("tooltip")).toHaveText(description);
  }

  // Its cap changes from this month on, and the Budget shows it.
  await mine.getByRole("button", { name: `Tope de ${name}` }).click();
  const cap = page.getByRole("form", { name: `Tope de ${name}` });
  await cap.getByLabel("Tope mensual").fill("41,00");
  await cap.getByRole("button", { name: "Guardar tope" }).click();
  await expect(status.filter({ hasText: `Tope de «${name}» desde` })).toContainText("41,00 €");
  await nav.getByRole("button", { name: "Presupuesto" }).click();
  await expect(
    page.getByRole("list").getByRole("listitem").filter({ hasText: name }),
  ).toContainText("41,00");

  // Merged into Otros, it leaves the list; undone from the recent changes, it is back.
  await nav.getByRole("button", { name: "Categorías" }).click();
  await mine.getByRole("button", { name: `Retirar ${name}` }).click();
  const retire = page.getByRole("form", { name: `Retirar ${name}` });
  // Otros is chosen before anything is touched, and the flat's Piso is not offered.
  await expect(retire.getByLabel("Fusionar con").locator("option:checked")).toHaveText("Otros");
  await expect(retire.getByLabel("Fusionar con")).not.toContainText("Piso");
  await retire.getByRole("button", { name: "Fusionar y retirar" }).click();
  await expect(mine).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "categories-merged"), fullPage: true });

  const merge = page
    .getByRole("list", { name: "Cambios recientes" })
    .getByRole("listitem")
    .filter({ hasText: `Retirada la categoría «${name}»` });
  await merge.getByRole("button", { name: "Deshacer" }).click();
  await expect(mine).toHaveCount(1);
  await page.screenshot({ path: screenshot(testInfo, "categories-undone"), fullPage: true });
});
