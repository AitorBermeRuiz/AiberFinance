import { screenshot } from "./screenshot.ts";
import { capturePurchase } from "./service.ts";
import { expect, test } from "./test.ts";

test("the app opens on the summary, which shows the month, its categories, its days and its year with their figures", async ({
  page,
  request,
}, testInfo) => {
  // A purchase of today, which the month's figures count.
  await capturePurchase(request, "RESUMEN ES", "9,35");
  await page.goto("/");

  const screens = page.getByRole("navigation", { name: "Pantallas" });
  await expect(screens.getByRole("button").first()).toHaveAccessibleName("Resumen");
  await expect(screens.getByRole("button", { name: "Resumen", exact: true })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("heading", { level: 1, name: "Resumen" })).toBeVisible();

  const month = page.getByLabel(/El mes, con lo pendiente/);
  await expect(month).toContainText("Gastos del mes");
  await expect(month).toContainText("Ingresos del mes");
  await expect(month).toContainText("Diferencia");
  await expect(month).not.toContainText(/ahorro/i);
  await expect(month).toHaveText(
    "Gastos del mes451,25 €Neto de reembolsosRevisar 9 gastos pendientesIngresos del mes352,05 €Sin traspasos entre tus cuentasDiferencia-99,20 €Ingresos menos gastos · no es saldo",
  );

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

test("a month with nothing spent yet says so, and a month whose flat lost money shows its income below zero", async ({
  page,
}, testInfo) => {
  // A made-up summary: the 1st of a month, and a month before it whose flat cost more than it
  // brought in.
  await page.route("/api/summary", (route) =>
    route.fulfill({
      json: {
        month: "2026-03",
        categories: [],
        days: [{ date: "2026-03-01", spent_cents: 0 }],
        year: [
          { month: "2026-01", expenses_cents: 91_235, income_cents: 143_210, partial: false },
          { month: "2026-02", expenses_cents: 87_640, income_cents: -18_530, partial: false },
          { month: "2026-03", expenses_cents: 0, income_cents: 0, partial: true },
        ],
        expected_cents: 0,
        difference: { personal_cents: 0, flat_cents: 0, total_cents: 0 },
        income_by_category: [],
        asset_results: [],
        pending_expenses: 0,
        squared: false,
        statements_until: null,
        balance_equations: [],
        reconciliation: { month: "2026-03", accounts: [], cards: [], balance_equations: [] },
      },
    }),
  );
  await page.goto("/");

  const categories = page.getByRole("region", { name: "Gasto por categoría" });
  await expect(categories).toContainText("Aún no hay gastos este mes.");
  await expect(page.getByRole("region", { name: "Ingresos por categoría" })).toContainText(
    "Aún no hay ingresos este mes.",
  );
  const year = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await year.getByText("Ver cifras").click();
  await expect(year.getByRole("row", { name: /Feb/ })).toContainText("-185,30");
  await page.screenshot({ path: screenshot(testInfo, "summary-empty-month"), fullPage: true });
});
