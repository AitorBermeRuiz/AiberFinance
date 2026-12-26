import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

// The demo store's net worth on NOW: its accounts' balances, nothing written for the flat, and
// the worth of the flat and of the investments missing.
test("net worth at cost lists each part, says what is missing and offers its figures", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Resumen anual" })
    .click();

  const section = page.getByRole("region", { name: "Patrimonio a coste" });
  await expect(section).toBeVisible();
  const parts = section.getByRole("list", { name: /^Partes del patrimonio a / });
  for (const name of ["Openbank", "Efectivo", "Inversiones", "Piso: lo puesto"]) {
    await expect(
      parts.getByRole("listitem").filter({ hasText: new RegExp(`^${name}`) }),
    ).toHaveCount(1);
  }
  // The worth of the flat and of the investments is missing, never 0.
  for (const name of ["Valor del piso", "Valor de las inversiones"]) {
    const row = parts.getByRole("listitem").filter({ hasText: name });
    await expect(row).toContainText("falta");
    await expect(row.getByRole("link", { name: "#103" })).toBeVisible();
  }
  // The flat's capital is not written: «Sin apuntar», never a bare zero.
  await expect(parts.getByRole("listitem")).toHaveText([
    "Openbank -724,81 €",
    "CaixaBank 1.984,80 €",
    "Efectivo 50,00 €",
    "Inversiones 10.000,00 €",
    "Piso: lo puesto Sin apuntar",
    "Piso: préstamo amortizado Sin apuntar",
    "Valor del pisofalta, #103",
    "Valor de las inversionesfalta, #103",
  ]);

  await section.getByText("Ver cifras").click();
  const table = section.getByRole("table", { name: "Patrimonio a coste al cierre de cada año" });
  await expect(table.getByRole("columnheader", { name: "Total" })).toBeVisible();
  // The accounts start in 2026 and the flat's first movement is in 2024: nothing is known of the
  // closed years, and their total says so, never 0,00 €.
  const beforeStart = "antes del arranque (01/11/2026)".repeat(4);
  await expect(table.getByRole("row")).toHaveText([
    "AñoOpenbankCaixaBankEfectivoInversionesPiso: lo puestoPiso: préstamo amortizadoTotal",
    `2022${beforeStart}antes del pisoantes del pisoSin datos`,
    `2023${beforeStart}antes del pisoantes del pisoSin datos`,
    `2024${beforeStart}Sin apuntarSin apuntarSin datos`,
    `2025${beforeStart}Sin apuntarSin apuntarSin datos`,
    "2026*-724,81 €1.984,80 €50,00 €10.000,00 €Sin apuntarSin apuntar11.309,99 €",
  ]);
  await page.screenshot({ path: screenshot(testInfo, "annual-net-worth"), fullPage: true });

  await page.getByRole("combobox", { name: "Año" }).selectOption("2023");
  await expect(section.locator(".net-worth-total")).toHaveText("Sin datos");
});
