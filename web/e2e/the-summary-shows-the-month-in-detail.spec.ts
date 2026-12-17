import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

test("the app opens on the summary, which shows the month and its categories with their figures", async ({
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

  await page.screenshot({ path: screenshot(testInfo, "summary"), fullPage: true });
});
