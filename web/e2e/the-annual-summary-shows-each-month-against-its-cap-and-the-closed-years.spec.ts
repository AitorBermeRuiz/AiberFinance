import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { expect, NOW, test } from "./test.ts";

// The demo's three years of made-up movements, read as they are: dated from the day the run
// starts, so the checks look at shapes, never at a figure another spec could change.
const monthShort = (date: Date) =>
  new Intl.DateTimeFormat("es-ES", { month: "short" })
    .format(date)
    .replace(/^./, (c) => c.toUpperCase())
    .replace(".", "");

async function openAnnual(page: Page) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Resumen anual" })
    .click();
  await expect(page.getByRole("heading", { level: 1, name: "Resumen anual" })).toBeVisible();
}

test("the year in progress stars its month and each category shows spent beside its cap", async ({
  page,
}, testInfo) => {
  await openAnnual(page);

  const table = page.getByRole("table", { name: /Gasto de cada categoría en cada mes/ });
  await expect(table.getByRole("columnheader", { name: `${monthShort(NOW)}*` })).toBeVisible();
  await expect(table.getByRole("row", { name: /^Total/ })).toBeVisible();
  await expect(table.getByRole("row", { name: /^Alimentación/ })).toContainText(" de ");
  await expect(page.getByText("Ingresos del mes")).toBeVisible();
  await expect(page.getByText("Gastos del mes")).toBeVisible();
  await expect(page.getByText("Ver cifras").first()).toBeVisible();
  await expect(page.getByText("Ver la diferencia acumulada")).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "annual-one-year"), fullPage: true });
});

test("every cap lists the month it started under «Ver cambios»", async ({ page }) => {
  await openAnnual(page);

  await page.getByText("Ver cambios").click();

  await expect(page.getByText(/desde .* de \d{4}/).first()).toBeVisible();
});

test("the year picker offers this year and a closed year is compared in the five-year view", async ({
  page,
}, testInfo) => {
  await openAnnual(page);
  const thisYear = NOW.getFullYear();
  await expect(page.getByRole("combobox", { name: "Año" })).toHaveValue(String(thisYear));

  const picker = page.getByRole("combobox", { name: "Año" });
  const toggle = page.getByRole("button", { name: "Un año" });
  // Relative to the toggle: a scrollbar appearing between views shifts both alike.
  const place = async () => {
    const [p, t] = [await picker.boundingBox(), await toggle.boundingBox()];
    return { dx: p!.x - t!.x, dy: p!.y - t!.y, width: p!.width, height: p!.height };
  };
  const before = await place();
  await page.getByRole("button", { name: "Últimos 5 años" }).click();

  // The picker stays where it was, dimmed: nothing moves between the views.
  await expect(picker).toBeDisabled();
  expect(await place()).toEqual(before);
  const table = page.getByRole("table", { name: /Gasto de cada categoría en cada año cerrado/ });
  await expect(table.getByRole("columnheader", { name: String(thisYear - 1) })).toBeVisible();
  await expect(table.getByRole("columnheader", { name: String(thisYear) })).toHaveCount(0);
  await expect(page.getByText("Gasto medio al año")).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "annual-five-years"), fullPage: true });
});

test("the Budget leads to the year instead of having a tab of its own", async ({ page }) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Presupuesto" })
    .click();

  await page.getByRole("button", { name: "Ver el año" }).click();

  await expect(page.getByRole("heading", { level: 1, name: "Resumen anual" })).toBeVisible();
});
