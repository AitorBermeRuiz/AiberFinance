import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { euros } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// The demo's three years of made-up movements, read as they are on NOW: its figures.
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
  await expect(table.getByRole("row", { name: /^Alimentación/ })).toHaveText(
    "Alimentación712,41 € de 320,00 €498,13 € de 320,00 €625,62 € de 320,00 €487,53 € de 320,00 €639,02 € de 320,00 €547,36 € de 320,00 €747,85 € de 320,00 €471,77 € de 320,00 €495,32 € de 320,00 €407,98 € de 320,00 €617,00 € de 320,00 €209,41 € de 320,00 €",
  );
  await expect(table.getByRole("row", { name: /^Total/ })).toHaveText(
    "Total1.573,11 €1.316,79 €1.793,68 €1.282,01 €1.552,44 €983,56 €1.482,38 €987,66 €989,93 €1.286,99 €1.302,21 €441,90 €",
  );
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
  await expect(page.getByText(/desde .* de \d{4}/)).toHaveText([
    "320,00 € desde enero de 2020",
    "70,00 € desde enero de 2020",
    `${euros(6000)} desde enero de 2020`,
    "150,00 € desde enero de 2020",
    "241,75 € desde diciembre de 2025 · antes 183,40 €",
    "183,40 € desde enero de 2020",
    "90,00 € desde enero de 2020",
    `${euros(4000)} desde enero de 2020`,
    "120,00 € desde enero de 2020",
    `${euros(20000)} desde enero de 2020`,
  ]);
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
  await expect(table.getByRole("row", { name: /^Total/ })).toHaveText(
    "Total850,90 €16.610,03 €16.646,64 €",
  );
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
