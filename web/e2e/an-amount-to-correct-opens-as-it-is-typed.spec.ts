import { openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("a rule, a cap and a figure of the flat open with their amount as it is typed", async ({
  page,
  request,
}) => {
  const text = "IMPORTE CORREGIDO";
  const rule = await request.post("/api/rules", {
    data: { match_text: text, category: "Ocio", amount_cents: 123457 },
  });
  expect(rule.ok()).toBe(true);
  const { categories } = await (await request.get("/api/categories")).json();
  const { id } = categories.find((category: { name: string }) => category.name === "Ocio");
  const cap = await request.put(`/api/categories/${id}/cap`, {
    data: { amount_cents: 234568, from_month: "2026-12" },
  });
  expect(cap.ok()).toBe(true);

  await page.goto("/");
  await openSettings(page, "Reglas");
  const row = page.getByRole("list", { name: "Reglas" }).getByRole("listitem");
  await row.filter({ hasText: text }).getByRole("button", { name: "Editar" }).click();
  await expect(page.getByLabel("Importe exacto")).toHaveValue("1234,57");

  await openSettings(page, "Categorías");
  await page.getByRole("button", { name: "Tope de Ocio" }).click();
  await expect(page.getByLabel("Tope mensual")).toHaveValue("2345,68");

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();
  const capital = page.getByRole("form", { name: "Lo puesto" });
  await page.getByRole("button", { name: /^(Apuntar|Cambiar) lo puesto$/ }).click();
  await capital.getByLabel("Lo puesto").fill("34.567,89");
  await capital.getByRole("button", { name: "Guardar" }).click();
  await expect(capital).toHaveCount(0);
  await page.getByRole("button", { name: "Cambiar lo puesto" }).click();
  await expect(capital.getByLabel("Lo puesto")).toHaveValue("34567,89");
});
