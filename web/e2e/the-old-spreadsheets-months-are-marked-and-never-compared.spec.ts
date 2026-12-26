import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

// The demo's Sheets totals run from June 2022 to November 2023; its purchases start in
// December 2023. So 2022 has nothing else and 2023 has both.
async function open(page: Page, name: string) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name, exact: true })
    .click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

const chooseYear = (page: Page, year: string) =>
  page.getByRole("combobox", { name: "Año" }).selectOption(year);

test("a year with both marks the spreadsheet's months, with no cap and out of its figures", async ({
  page,
}, testInfo) => {
  await open(page, "Resumen anual");
  await chooseYear(page, "2023");

  await expect(page.getByText(/† Totales de Sheets: no entran en las cifras/)).toBeVisible();
  const table = page.getByRole("table", { name: /Gasto de cada categoría en cada mes de 2023/ });
  await expect(table.getByRole("columnheader")).toHaveText([
    "Categoría",
    ...["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov"].map(
      (month) => `${month}†`,
    ),
    "Dic",
  ]);
  const food = table.getByRole("row", { name: /^Alimentación/ });
  await expect(food.getByRole("cell").first()).not.toContainText(" de ");
  await expect(food.getByRole("cell").last()).toContainText(" de 320,00 €");
  // Only December's purchases: what the year view says of 2023 without its totals.
  await expect(page.getByLabel("Cifras de 2023")).toContainText("850,90 €");

  const months = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await expect(months).toContainText("† Totales de Sheets");
  await months.getByText("Ver cifras").click();
  const may = months.getByRole("row", { name: /^May†/ }).first();
  await expect(may).toHaveText("May†1.437,68 €825,27 €612,41 €"); // income, expenses, difference
  await page.screenshot({ path: screenshot(testInfo, "sheets-mixed-year"), fullPage: true });
});

test("a year with nothing else shows its own figures, marked", async ({ page }, testInfo) => {
  await open(page, "Resumen anual");
  await chooseYear(page, "2022");

  await expect(
    page.getByText(/† Totales de Sheets: el año entero sale de la hoja antigua/),
  ).toBeVisible();
  await expect(page.getByLabel("Cifras de 2022")).not.toContainText("Gastos netos0,00 €");
  await page.screenshot({ path: screenshot(testInfo, "sheets-only-year"), fullPage: true });
});

test("neither the year before nor the five closed years compare them with the system's", async ({
  page,
}, testInfo) => {
  await open(page, "Resumen anual");
  await chooseYear(page, "2024");
  await expect(page.getByText(/^Sin comparar con 2023: los totales de Sheets/)).toBeVisible();

  await page.getByRole("button", { name: "Últimos 5 años" }).click();

  await expect(
    page.getByText(/^Solo años cerrados.* por tener solo totales de Sheets: 2022\./),
  ).toBeVisible();
  await expect(
    page.getByText(/Sin sus meses de totales de Sheets y fuera de la media: 2023\./),
  ).toBeVisible();
  await expect(page.getByLabel("Cifras de los años cerrados")).toContainText(
    "Gasto medio al año16.628,34 €", // 2024 and 2025
  );
  const table = page.getByRole("table", { name: /Gasto de cada categoría en cada año cerrado/ });
  await expect(table.getByRole("columnheader")).toHaveText(["Categoría", "2023", "2024", "2025"]);
  await page.screenshot({ path: screenshot(testInfo, "sheets-five-years"), fullPage: true });
});

test("the Budget and the Cuadre of one of those months have no cap and nothing to square", async ({
  page,
}, testInfo) => {
  await open(page, "Presupuesto");
  await page.getByLabel("Mes").fill("2023-05");
  const personal = page.getByRole("region", { name: "Personal" });
  await expect(personal).toContainText("Totales de Sheets: sin tope ni cuadre");
  await expect(personal).not.toContainText("Presupuesto");
  await expect(page.getByRole("progressbar")).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "sheets-budget"), fullPage: true });

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await page.getByLabel("Mes").fill("2023-05");
  await expect(page.getByText(/^Totales de Sheets: .* no se cuadra con el banco/)).toBeVisible();
  await expect(page.getByText("Sin cuadrar")).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "sheets-reconciliation"), fullPage: true });
});

test("the movements list names each one a total", async ({ page }, testInfo) => {
  await open(page, "Movimientos");
  await page.getByLabel("Mes").fill("2023-05");

  const list = page.getByRole("list", { name: "Movimientos" });
  await expect(list.getByRole("listitem")).toHaveCount(6);
  await expect(list.getByText("Total de Sheets")).toHaveCount(6);
  await page.screenshot({ path: screenshot(testInfo, "sheets-movements"), fullPage: true });
});

test("the Summary's year chart and the flat's year mark them too", async ({ page }, testInfo) => {
  // The demo's current year has none and its flat is not in the spreadsheet: made up here.
  await page.route("/api/summary", async (route) => {
    const summary = await (await route.fetch()).json();
    summary.year[0].sheets = true;
    await route.fulfill({ json: summary });
  });
  await page.route("/api/assets/*/year", async (route) => {
    const year = await (await route.fetch()).json();
    year.months[0].sheets = true;
    await route.fulfill({ json: year });
  });
  await page.goto("/");
  const year = page.getByRole("region", { name: "Ingresos y gastos, mes a mes" });
  await expect(year).toContainText("† Totales de Sheets: no se comparan con los demás meses.");
  await year.getByText("Ver cifras").click();
  await expect(year.getByRole("rowheader", { name: "Ene†" })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "sheets-summary"), fullPage: true });

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();
  await page.getByRole("button", { name: "Año" }).click();
  await expect(page.getByRole("rowheader", { name: "enero†" })).toBeVisible();
  await expect(page.getByText(/† Totales de Sheets: no entran en el total/)).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "sheets-flat-year"), fullPage: true });
});
