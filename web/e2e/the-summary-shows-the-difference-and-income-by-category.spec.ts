import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// A made-up month: the figures of the ticket, whatever the flat did.
async function withMonth(
  page: import("@playwright/test").Page,
  month: Record<string, unknown>,
  totals: { expenses_cents: number; income_cents: number },
) {
  await page.route("/api/summary", async (route) => {
    const real = await (await route.fetch()).json();
    await route.fulfill({
      json: {
        ...real,
        month: "2026-10",
        categories: [],
        days: [{ date: "2026-10-31", spent_cents: totals.expenses_cents }],
        year: [{ month: "2026-10", ...totals, partial: false }],
        ...month,
      },
    });
  });
}

test("the summary splits what happened from what is still to go out, and the difference in three lines", async ({
  page,
}, testInfo) => {
  await withMonth(
    page,
    {
      expected_cents: 21_130,
      difference: { personal_cents: 69_008, flat_cents: 18_745, total_cents: 87_753 },
      pending_expenses: 0,
      income_by_category: [
        { category: "Nómina", cents: 189_445, assets: [] },
        { category: "Rentas", cents: 18_745, assets: [{ asset: "Piso Ejemplo", cents: 18_745 }] },
      ],
      asset_results: [{ asset: "Piso Ejemplo", cents: 18_745 }],
    },
    { expenses_cents: 120_437, income_cents: 208_190 },
  );
  await page.goto("/");

  const month = page.getByLabel(/El mes, con lo pendiente/);
  await expect(month).toContainText("1.204,37");
  await expect(month).toContainText("2.081,90");
  await expect(month).toContainText("+877,53");
  const lines = page.getByRole("region", { name: "La diferencia en tres líneas" });
  await expect(lines.getByRole("listitem")).toHaveText([
    /Personal\s*\+690,08/,
    /Piso\s*\+187,45/,
    /Total\s*\+877,53/,
  ]);
  await expect(lines).toContainText("Aún por salir 211,30");
  await expect(month).not.toContainText("211,30");
  await expect(page.getByLabel(/El mes, con lo pendiente/)).not.toContainText(/ahorro/i);

  const income = page.getByRole("region", { name: "Ingresos por categoría" });
  await expect(income.getByRole("list", { name: "Categorías de ingreso" })).toContainText("Rentas");
  await income.getByText("Ver cifras").click();
  await expect(income.getByRole("table")).toContainText("Rentas · Piso Ejemplo");
  await page.screenshot({ path: screenshot(testInfo, "summary-difference"), fullPage: true });
});

test("a month where the flat subtracts draws only the positive income and says what the flat took off", async ({
  page,
}, testInfo) => {
  await withMonth(
    page,
    {
      expected_cents: 0,
      difference: { personal_cents: 189_445, flat_cents: -9_614, total_cents: 179_831 },
      pending_expenses: 0,
      income_by_category: [
        { category: "Nómina", cents: 189_445, assets: [] },
        { category: "Rentas", cents: -9_614, assets: [{ asset: "Piso Ejemplo", cents: -9_614 }] },
      ],
      asset_results: [{ asset: "Piso Ejemplo", cents: -9_614 }],
    },
    { expenses_cents: 0, income_cents: 179_831 },
  );
  await page.goto("/");

  const income = page.getByRole("region", { name: "Ingresos por categoría" });
  const legend = income.getByRole("list", { name: "Categorías de ingreso" });
  await expect(legend).toContainText("Nómina");
  await expect(legend).not.toContainText("Rentas");
  await expect(income).toContainText("Piso Ejemplo restó 96,14");
  const lines = page.getByRole("region", { name: "La diferencia en tres líneas" });
  await expect(lines).toContainText(/Piso\s*-96,14/);
  await page.screenshot({ path: screenshot(testInfo, "summary-flat-subtracts"), fullPage: true });
});

test("a month where the flat only paid says nothing came in positive, not that nothing came in", async ({
  page,
}) => {
  await withMonth(
    page,
    {
      expected_cents: 0,
      difference: { personal_cents: 0, flat_cents: -6_500, total_cents: -6_500 },
      pending_expenses: 0,
      income_by_category: [
        { category: "Rentas", cents: -6_500, assets: [{ asset: "Piso Ejemplo", cents: -6_500 }] },
      ],
      asset_results: [{ asset: "Piso Ejemplo", cents: -6_500 }],
    },
    { expenses_cents: 0, income_cents: -6_500 },
  );
  await page.goto("/");

  const income = page.getByRole("region", { name: "Ingresos por categoría" });
  await expect(income).toContainText("Este mes no ha entrado nada en positivo.");
  await expect(income).not.toContainText("Aún no hay ingresos este mes.");
  await expect(income).toContainText("Piso Ejemplo restó 65,00");
});

test("the count of expenses to review leads to the inbox", async ({ page }) => {
  // Made up, so no pending expense is left in the store for the inbox's own tests.
  await withMonth(page, { pending_expenses: 3 }, { expenses_cents: 5_000, income_cents: 0 });
  await page.goto("/");

  await page.getByRole("button", { name: "Revisar 3 gastos pendientes" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Bandeja" })).toBeVisible();
});
