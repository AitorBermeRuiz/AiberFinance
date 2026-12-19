import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase } from "./service.ts";

test("a movement is found by its text and status, opened, and marked «Se repite» from its detail", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: each size has texts of its own.
  const size = testInfo.project.name.toUpperCase();
  const charge = `BUSCADO ${size}`;
  const found = await capturePurchase(request, `${charge} ES`, "14,20");
  const other = await capturePurchase(request, `OTRO ${size} ES`, "3,10");

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Movimientos" })
    .click();
  const filters = page.getByRole("form", { name: "Filtros" });
  const rows = page.getByRole("list", { name: "Movimientos" }).getByRole("listitem");

  await filters.getByLabel("Mes").fill("2026-12");
  await expect(filters.getByText("diciembre de 2026")).toBeVisible();
  // The month's hint hangs below its box without lifting it out of line with the others.
  const top = async (label: string) => (await filters.getByLabel(label).boundingBox())?.y;
  // On the Mac the month, account, category and status share a row and the text search
  // spans the one below; the iPhone stacks them.
  if (testInfo.project.name === "mac") {
    for (const label of ["Cuenta", "Categoría", "Estado"])
      expect(await top(label)).toBe(await top("Mes"));
    const form = await filters.boundingBox();
    const text = await filters.getByLabel("Texto").boundingBox();
    expect(text?.y).toBeGreaterThan((await top("Mes")) ?? 0);
    expect(text?.width).toBeCloseTo(form?.width ?? 0, 0);
  }
  // The box fits the longest month the native picker writes, with its calendar icon.
  const room = await filters.getByLabel("Mes").evaluate((input: HTMLInputElement) => {
    const style = getComputedStyle(input);
    const context = document.createElement("canvas").getContext("2d")!;
    context.font = style.font;
    const inner =
      input.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    return inner - context.measureText("septiembre de 2026").width;
  });
  expect(room).toBeGreaterThanOrEqual(24);
  await filters.getByLabel("Mes").fill(new Date().toISOString().slice(0, 7));
  await filters.getByLabel("Texto").fill(charge);
  await expect(rows).toHaveCount(1);
  await expect(rows.first()).toContainText("Pendiente");
  await filters.getByLabel("Estado").selectOption("Confirmado");
  await expect(rows).toHaveCount(0);
  await filters.getByLabel("Estado").selectOption("Pendiente");
  await expect(rows).toHaveCount(1);
  await page.screenshot({ path: screenshot(testInfo, "movements-filtered"), fullPage: true });

  await rows.first().getByRole("button", { name: "Ver detalle" }).click();
  const detail = page.getByRole("region", { name: "Detalle" });
  await expect(detail).toContainText("Sin línea del extracto");
  await page.screenshot({ path: screenshot(testInfo, "movements-detail"), fullPage: true });

  await detail.getByRole("button", { name: "Se repite" }).click();
  await detail.getByLabel("Frecuencia").selectOption("Cada mes");
  await detail.getByRole("button", { name: "Guardar" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: "Marcado el pago recurrente" }),
  ).toBeVisible();
  await expect(detail).toContainText("Recurrente");
  // The rule confirmed it, so the «Pendiente» filter no longer lists it.
  await expect(rows).toHaveCount(0);
  await filters.getByLabel("Estado").selectOption("Todos");
  await expect(rows.first().getByRole("img", { name: "Recurrente" })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "movements-repeats"), fullPage: true });

  // Undo gives back a pending expense that does not repeat: the open detail says so.
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(detail).not.toContainText("Recurrente");
  await expect(detail).toContainText("Pendiente");
  await expect(detail.getByRole("button", { name: "Se repite" })).toBeVisible();

  await detail.getByRole("button", { name: "No existió" }).click();
  await expect(rows).toHaveCount(0);
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(rows).toHaveCount(1);

  // The store is shared: leave nothing pending for the specs that review the inbox.
  for (const id of [found, other]) await request.delete(`/api/movements/${id}`);
});
