import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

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

test("the summary splits what happened from what is still to go out, and opens the difference and the income to their parts", async ({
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

  await expect(page.getByRole("region", { name: "Gastos del mes" })).toContainText("1.204,37");
  const money = page.getByRole("region", { name: "Entra y sale" });
  await expect(money).toContainText("Ingresos2.081,90");
  await expect(money).toContainText("Diferencia+877,53");
  await expect(money).toContainText("Aún por salir211,30");
  await expect(money).not.toContainText(/ahorro/i);
  await money.getByText("Diferencia", { exact: true }).click();
  const parts = money.getByRole("list", { name: "Partes de la diferencia" });
  await expect(parts.getByRole("listitem")).toHaveText([/Personal\s*\+690,08/, /Piso\s*\+187,45/]);

  await money.getByText("Ingresos", { exact: true }).click();
  await expect(
    money.getByRole("list", { name: "Ingresos por categoría" }).getByRole("listitem"),
  ).toHaveText([/^Nómina · 91,0\s%\s*1\.894,45/, /^Rentas · Piso Ejemplo · 9,0\s%\s*187,45/]);
  await page.screenshot({ path: screenshot(testInfo, "summary-difference"), fullPage: true });
});

test("a month where the flat subtracts lists it below zero and says what the flat took off", async ({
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

  const money = page.getByRole("region", { name: "Entra y sale" });
  await money.getByText("Ingresos", { exact: true }).click();
  const lines = money.getByRole("list", { name: "Ingresos por categoría" });
  // One line alone above zero has no share to give.
  await expect(lines.getByRole("listitem")).toHaveText([
    /^Nómina\s*1\.894,45/,
    /^Rentas · Piso Ejemplo\s*-96,14/,
  ]);
  await expect(money.getByText("Piso Ejemplo restó 96,14")).toBeVisible();
  await money.getByText("Diferencia", { exact: true }).click();
  await expect(money.getByRole("list", { name: "Partes de la diferencia" })).toContainText(
    /Piso\s*-96,14/,
  );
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

  const income = page.getByRole("region", { name: "Entra y sale" });
  await income.getByText("Ingresos", { exact: true }).click();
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
