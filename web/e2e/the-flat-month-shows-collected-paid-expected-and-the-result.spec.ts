import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { expect, NOW, test } from "./test.ts";

// The flat's month with the ticket's figures, whatever the demo's flat did: the service's own
// reading of it is tested through its API.
const base = {
  asset: "Piso Ejemplo",
  month: "2026-10",
  collected_cents: 64_000,
  collected: [{ date: "2026-10-04", category: "Rentas", cents: 64_000 }],
  paid_cents: 28_795,
  paid: [
    {
      date: "2026-10-01",
      name: "Préstamo",
      cents: 23_318,
      cost_cents: 23_318,
      refunded_cents: 0,
      yearly: false,
    },
    {
      date: "2026-10-03",
      name: "Seguro del piso",
      cents: 4_127,
      cost_cents: 4_127,
      refunded_cents: 0,
      yearly: false,
    },
    {
      date: "2026-10-05",
      name: "Comunidad",
      cents: 1_350,
      cost_cents: 1_350,
      refunded_cents: 0,
      yearly: false,
    },
  ],
  planned_cents: 30_000,
  expected_cents: 0,
  expected: [],
  result_cents: 35_205,
  result_with_expected_cents: 35_205,
  rent_not_collected: false,
};

async function withMonth(page: Page, month: Record<string, unknown>) {
  await page.route("**/api/assets/*/month*", (route) =>
    route.fulfill({ json: { ...base, ...month } }),
  );
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Piso" })).toBeVisible();
}

test("a normal month collects the rent, pays line by line and still expects a payment", async ({
  page,
}, testInfo) => {
  await withMonth(page, {
    expected_cents: 5_000,
    expected: [{ name: "Luz del piso", day: 28, cents: 5_000 }],
    result_with_expected_cents: 30_205,
  });

  const collected = page.getByRole("region", { name: "Cobrado" });
  await expect(collected).toContainText("640,00");
  const paid = page.getByRole("region", { name: "Pagado" });
  await expect(paid).toContainText("287,95");
  await expect(paid).toContainText("Previsto: 300,00");
  await expect(paid.getByRole("listitem")).toHaveText([
    /Préstamo.*233,18/,
    /Seguro del piso.*41,27/,
    /Comunidad.*13,50/,
  ]);
  const expected = page.getByRole("region", { name: "Esperado" });
  await expect(expected).toContainText("Luz del piso");
  await expect(expected).toContainText("no cuenta en lo pagado");
  const result = page.getByRole("region", { name: "Resultado" });
  await expect(result).toContainText("+352,05");
  await expect(result).toContainText("Con lo esperado, +302,05");
  await expect(page.getByText(/sin cobrar/)).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "piso-normal-month"), fullPage: true });
});

test("the month of a yearly payment notes it beside paid", async ({ page }, testInfo) => {
  await withMonth(page, {
    month: "2026-05",
    paid_cents: 28_763,
    paid: [
      {
        date: "2026-05-16",
        name: "IBI",
        cents: 28_763,
        cost_cents: 28_763,
        refunded_cents: 0,
        yearly: true,
      },
    ],
    result_cents: 35_237,
    result_with_expected_cents: 35_237,
  });

  const paid = page.getByRole("region", { name: "Pagado" });
  await expect(paid).toContainText("Incluye IBI anual: 287,63");
  await expect(paid.getByRole("listitem")).toContainText("cada año");
  await expect(page.getByRole("region", { name: "Esperado" })).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "piso-yearly-month"), fullPage: true });
});

test("a month without rent says so, collects nothing and shows a negative result", async ({
  page,
}, testInfo) => {
  await withMonth(page, {
    month: "2026-08",
    collected_cents: 0,
    collected: [],
    result_cents: -28_795,
    result_with_expected_cents: -28_795,
    rent_not_collected: true,
  });

  await expect(page.getByText("Alquiler de agosto sin cobrar")).toBeVisible();
  await expect(page.getByRole("region", { name: "Cobrado" })).toContainText("0,00");
  await expect(page.getByRole("region", { name: "Resultado" })).toContainText("-287,95");
  await page.screenshot({ path: screenshot(testInfo, "piso-month-without-rent"), fullPage: true });
});

test("a bill the tenant paid back shows what came back and counts nothing", async ({ page }) => {
  await withMonth(page, {
    paid_cents: 0,
    paid: [
      {
        date: "2026-10-28",
        name: "Luz del piso",
        cents: 0,
        cost_cents: 6_200,
        refunded_cents: 6_200,
        yearly: false,
      },
    ],
    result_cents: 64_000,
    result_with_expected_cents: 64_000,
  });

  const line = page.getByRole("region", { name: "Pagado" }).getByRole("listitem");
  await expect(line).toContainText("62,00 € − 62,00 € devueltos");
  await expect(page.getByRole("region", { name: "Pagado" })).toContainText("0,00");
});

test("the Summary says when the rent has not been collected", async ({ page }, testInfo) => {
  await page.route("**/api/summary", async (route) => {
    const real = await (await route.fetch()).json();
    await route.fulfill({ json: { ...real, rent_not_collected: true } });
  });
  await page.goto("/");

  const month = new Intl.DateTimeFormat("es-ES", { month: "long" });
  await expect(page.getByText(`Alquiler de ${month.format(NOW)} sin cobrar`)).toBeVisible();
  await page.screenshot({
    path: screenshot(testInfo, "summary-rent-not-collected"),
    fullPage: true,
  });
});
