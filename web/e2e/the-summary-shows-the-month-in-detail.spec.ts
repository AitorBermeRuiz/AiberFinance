import { formatCents } from "../src/format/cents.ts";
import { screenshot } from "./screenshot.ts";
import { capturePurchase } from "./service.ts";
import { expect, test } from "./test.ts";

test("the app opens on the summary, which says what the month spent, what is left of its budget, any day's figure and the year's", async ({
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

  // The answer first: what was spent, what is left of the budget and the way to what waits.
  const spent = page.getByRole("region", { name: "Gastos del mes" });
  await expect(spent).toContainText("Gastos del mes · hasta el 16 dic");
  await expect(spent).toContainText("451,25 €");
  const { personal } = await (await request.get("/api/budget")).json();
  await expect(spent).toContainText(`Presupuesto ${formatCents(personal.budget_cents)}`);
  await expect(spent).toContainText(
    `Te quedan ${formatCents(personal.surplus_cents)} de tu presupuesto`,
  );
  await expect(spent.getByRole("button")).toHaveText("Revisar 9 gastos pendientes");

  // Its line gives any day's figure, and today's again when it is left.
  const line = spent.getByRole("slider", { name: "Gasto acumulado por día" });
  await line.press("ArrowLeft");
  await expect(spent).toContainText("hasta el 15 dic");
  await expect(line).toHaveAttribute("aria-valuetext", /^15 dic: /);
  await line.blur();
  await expect(spent).toContainText("hasta el 16 dic");
  await expect(spent).toContainText("451,25 €");

  const money = page.getByRole("region", { name: "Entra y sale" });
  await expect(money).toContainText("Ingresos352,05 €");
  await expect(money).toContainText("Diferencia-99,20 €");
  await expect(page.getByRole("main")).not.toContainText(/ahorro/i);
  await page.getByText("Cómo se cuentan estas cifras").click();
  await expect(page.getByText("El mes en curso es provisional", { exact: false })).toBeVisible();

  // The month in progress carries * in the year's table, and the note says why.
  const year = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await expect(year).toContainText("no se compara como un mes cerrado");
  await year.getByText("Ver cifras").click();
  const thisMonth = year.getByRole("row").last();
  await expect(thisMonth).toContainText("*");
  // The year's figures for this month are the month's own: one read, the same numbers.
  await expect(thisMonth).toContainText("451,25 €");

  await page.screenshot({ path: screenshot(testInfo, "summary"), fullPage: true });
});

test("a budget that cannot be read leaves the month's figures, and is asked for again", async ({
  page,
}) => {
  let answers = 0;
  await page.route("/api/budget", (route) => {
    answers += 1;
    return answers === 1 ? route.fulfill({ status: 500, body: "{}" }) : route.continue();
  });
  await page.goto("/");

  const spent = page.getByRole("region", { name: "Gastos del mes" });
  await expect(spent).toContainText("No se ha podido leer el presupuesto.");
  await expect(spent).toContainText("Revisar 8 gastos pendientes");
  await spent.getByRole("button", { name: "Volver a intentarlo" }).click();
  await expect(spent).toContainText(/de tu presupuesto/);
});

test("a month with nothing spent yet says so, its button counts what waits from before, and a month whose flat lost money shows its income below zero", async ({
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
  const money = page.getByRole("region", { name: "Entra y sale" });
  await money.getByText("Ingresos", { exact: true }).click();
  await expect(money).toContainText("Aún no hay ingresos este mes.");
  await expect(page.getByRole("region", { name: "En el banco" })).toContainText(
    "Aún no hay extractos",
  );
  // Nothing of the month waits; the demo's inbox still does.
  await expect(page.getByRole("button", { name: "Revisar 8 pendientes" })).toBeEnabled();
  const year = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await year.getByText("Ver cifras").click();
  await expect(year.getByRole("row", { name: /Feb/ })).toContainText("-185,30");
  await page.screenshot({ path: screenshot(testInfo, "summary-empty-month"), fullPage: true });
});
