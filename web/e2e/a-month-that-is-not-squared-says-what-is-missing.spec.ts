import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase } from "./service.ts";

// Today's month in Madrid, 'YYYY-MM', and the month before it.
const thisMonth = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" })
  .format(new Date())
  .slice(0, 7);
const previous = new Date(`${thisMonth}-01T12:00:00Z`);
previous.setUTCMonth(previous.getUTCMonth() - 1);
const lastMonth = previous.toISOString().slice(0, 7);

test("the Reconciliation screen says what a month is missing, and a month with its statement in place has nothing missing", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store: each captures a purchase of its own amount, which no
  // statement line joins.
  const size = testInfo.project.name;
  const merchant = `TIENDA CUADRE ${size.toUpperCase()}`;
  await capturePurchase(request, merchant, size === "iphone" ? "17,31" : "28,42");

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await expect(page.getByRole("heading", { name: "Cuadre" })).toBeVisible();

  // This month: the purchase has no line, so the month is not squared.
  await page.getByLabel("Mes").fill(thisMonth);
  const openbank = page.getByRole("region", { name: "Openbank", exact: true });
  await expect(openbank.getByRole("status")).toHaveText("Sin cuadrar");
  await expect(
    openbank
      .getByRole("list", { name: "Comprobaciones de Openbank" })
      .getByRole("listitem")
      .filter({ hasText: "Ningún movimiento sin línea" }),
  ).toContainText("No");
  await expect(
    openbank.getByRole("list", { name: "Movimientos sin línea de Openbank" }),
  ).toContainText(merchant);
  await page.screenshot({ path: screenshot(testInfo, "reconciliation"), fullPage: true });

  // Last month: the demo's statement holds every purchase of the complete months since the
  // account started and reaches the 5th, so none of those checks fails. (Whether the month
  // is squared also depends on the balances of every line uploaded, which other specs add.)
  await page.getByLabel("Mes").fill(lastMonth);
  const checks = openbank.getByRole("list", { name: "Comprobaciones de Openbank" });
  for (const check of [
    "Toda línea tiene su movimiento",
    "Ningún movimiento sin línea",
    "Los extractos llegan al 5 del mes siguiente",
  ]) {
    await expect(checks.getByRole("listitem").filter({ hasText: check })).toContainText("Sí");
  }
  // CaixaBank has no statement at all.
  await expect(page.getByRole("region", { name: "CaixaBank" }).getByRole("status")).toHaveText(
    "Sin cuadrar",
  );
  await page.screenshot({
    path: screenshot(testInfo, "reconciliation-last-month"),
    fullPage: true,
  });
});
