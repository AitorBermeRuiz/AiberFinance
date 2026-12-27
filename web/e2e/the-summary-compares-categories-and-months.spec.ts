import { expect, test } from "./test.ts";

test("each category shows its share and its cap, and leads to its movements of the month", async ({
  page,
}) => {
  await page.goto("/");
  const categories = page.getByRole("region", { name: "Gasto por categoría" });
  const leisure = categories.getByRole("group").filter({ hasText: "Ocio" });
  await expect(leisure).toContainText(/Ocio[\d,]+\s%[\d.,]+\s€/);
  await expect(leisure).toContainText(/Tope [\d.,]+\s€/);

  await leisure.getByText("Ocio", { exact: true }).click();
  await leisure.getByRole("button", { name: "Ver sus movimientos" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Movimientos" })).toBeVisible();
  await expect(page.getByLabel("Categoría")).toHaveValue("Ocio");
  await expect(page.getByLabel("Mes")).toHaveValue("2026-12");

  // Opened from the navigation, Movimientos starts with no category.
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  await nav.getByRole("button", { name: "Bandeja" }).click();
  await nav.getByRole("button", { name: "Movimientos" }).click();
  await expect(page.getByLabel("Categoría")).toHaveValue("");
});

test("pressing a month of the year shows what came in and went out that month", async ({
  page,
}) => {
  await page.goto("/");
  const year = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await expect(year).toContainText("diciembre, en curso");

  await year.getByRole("button", { name: "Sep", exact: true }).click();
  await expect(year).toContainText("septiembre");
  await expect(year.getByRole("definition").first()).toHaveText(/^-287,95\s€$/);
});

test("a category with more refunded than spent is listed below zero, with no share", async ({
  page,
}) => {
  await page.route("/api/summary", async (route) => {
    const summary = await (await route.fetch()).json();
    summary.categories = [
      { category: "Ropa", spent_cents: -2_500 },
      { category: "Ocio", spent_cents: 7_500 },
      { category: "Transporte", spent_cents: 2_500 },
    ];
    await route.fulfill({ json: summary });
  });
  await page.goto("/");
  const rows = page.getByRole("region", { name: "Gasto por categoría" }).getByRole("group");
  await expect(rows).toHaveText([/^Ocio75,0\s%75,00/, /^Transporte25,0\s%25,00/, /^Ropa-25,00/]);
});
