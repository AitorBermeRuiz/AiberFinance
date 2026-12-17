import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

test("the app opens on the summary, which shows the month, its categories, its days and its year with their figures", async ({
  page,
}, testInfo) => {
  await page.goto("/");

  const screens = page.getByRole("navigation", { name: "Pantallas" });
  await expect(screens.getByRole("button").first()).toHaveAccessibleName("Resumen");
  await expect(screens.getByRole("button", { name: "Resumen" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();

  const month = page.getByLabel(/El mes, con lo pendiente/);
  await expect(month).toContainText("Gastos del mes");
  await expect(month).toContainText("Ingresos del mes");
  await expect(month).toContainText("Diferencia");
  await expect(month).not.toContainText(/ahorro/i);

  // Each chart names its series in text and gives its figures in a table.
  const categories = page.getByRole("region", { name: "Gasto por categoría" });
  await expect(categories.getByRole("list", { name: "Categorías" })).toBeVisible();
  await categories.getByText("Ver cifras").click();
  await expect(categories.getByRole("table")).toContainText("Categoría");

  const days = page.getByRole("region", { name: "Así se acumula tu gasto" });
  await days.getByText("Ver cifras").click();
  await expect(days.getByRole("table")).toContainText("Acumulado");

  // The month in progress carries * in the year's chart and table, and the note says why.
  const year = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await expect(year).toContainText("Ingresos del mes");
  await expect(year).toContainText("Gastos del mes");
  await expect(year).toContainText("no se compara como un mes cerrado");
  await year.getByText("Ver cifras").click();
  const thisMonth = year.getByRole("row").last();
  await expect(thisMonth).toContainText("*");
  // The year's figures for this month are the month's own: one read, the same numbers.
  const spent = await month.getByRole("definition").first().textContent();
  await expect(thisMonth).toContainText(spent ?? "missing");

  await page.screenshot({ path: screenshot(testInfo, "summary"), fullPage: true });
});
