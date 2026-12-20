import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { expect, NOW, test } from "./test.ts";

// The demo's flat, read as it is: its history is dated from the day the run starts. Its yearly
// payment (the IBI) falls every 16 May and its tenant skips one month, three months ago.
const month = new Intl.DateTimeFormat("es-ES", { month: "long" });

async function openYear(page: Page, year?: number) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();
  await page.getByRole("button", { name: "Año" }).click();
  if (year !== undefined) await page.getByLabel("Año").selectOption(String(year));
  await expect(
    page.getByRole("heading", { level: 2, name: year === undefined ? /^\d{4}$/ : String(year) }),
  ).toBeVisible();
}

const rowOf = (page: Page, name: string) =>
  page.getByRole("row").filter({ has: page.getByRole("rowheader", { name }) });

test("the year in progress stars the month in progress and averages the months over", async ({
  page,
}, testInfo) => {
  await openYear(page);

  const rows = page.getByRole("row").filter({ has: page.getByRole("rowheader") });
  await expect(rows.last().getByRole("rowheader")).toHaveText(`${month.format(NOW)}*`);
  await expect(page.getByText("Mes en curso: no entra en la media.")).toBeVisible();
  await expect(page.getByText("Total del año")).toBeVisible();
  await expect(page.getByText("Media mensual")).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "piso-year-in-progress"), fullPage: true });
});

test("a closed year shows its yearly payment whole in its month", async ({ page }, testInfo) => {
  await openYear(page, NOW.getFullYear() - 1);

  await expect(page.getByRole("row").filter({ has: page.getByRole("rowheader") })).toHaveCount(12);
  await expect(page.getByText(/Mes en curso/)).toHaveCount(0);
  // The IBI of 287,63 on top of the 287,95 the flat pays every month.
  await expect(rowOf(page, "mayo")).toContainText("575,58");
  await page.screenshot({ path: screenshot(testInfo, "piso-year-yearly-payment"), fullPage: true });
});

test("the month without rent collects nothing and has a negative result", async ({
  page,
}, testInfo) => {
  const skipped = new Date(NOW);
  skipped.setDate(1);
  skipped.setMonth(skipped.getMonth() - 3);
  await openYear(page, skipped.getFullYear());

  const row = rowOf(page, month.format(skipped));
  await expect(row.getByRole("cell").first()).toHaveText("0,00 €");
  await expect(row.getByRole("cell").last()).toContainText("-");
  await page.screenshot({ path: screenshot(testInfo, "piso-year-without-rent"), fullPage: true });
});

test("a year that cannot be read can be left, and the choices survive switching views", async ({
  page,
}) => {
  const failing = NOW.getFullYear() - 1;
  await page.route(`**/api/assets/*/year?year=${failing}`, (route) =>
    route.fulfill({ status: 500, json: { detail: "boom" } }),
  );
  await openYear(page);
  const picker = page.getByLabel("Año");

  await picker.selectOption(String(failing));
  await expect(page.getByRole("status")).toBeVisible();
  await expect(picker).toBeVisible();
  await expect(picker).toHaveValue(String(failing));
  await picker.selectOption(String(NOW.getFullYear() - 2));
  await expect(page.getByRole("heading", { level: 2, name: String(failing - 1) })).toBeVisible();

  await page.getByRole("button", { name: "Mes" }).click();
  await page.getByLabel("Mes", { exact: true }).fill("2025-06");
  await page.getByRole("button", { name: "Año" }).click();
  await expect(page.getByLabel("Año")).toHaveValue(String(failing - 1));
  await page.getByRole("button", { name: "Mes" }).click();
  await expect(page.getByLabel("Mes", { exact: true })).toHaveValue("2025-06");
});
