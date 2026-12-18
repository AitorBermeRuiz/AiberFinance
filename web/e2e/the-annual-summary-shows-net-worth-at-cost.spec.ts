import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// The store is shared by every spec: the checks look at what is always there (the accounts,
// the missing worth) and never at a figure another spec writes, like the flat's capital.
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
  // The flat's capital is a figure or «Sin apuntar», never a bare zero.
  await expect(parts.getByRole("listitem").filter({ hasText: "Piso: lo puesto" })).toContainText(
    /Sin apuntar|\d.*€/,
  );

  await section.getByText("Ver cifras").click();
  const table = section.getByRole("table", { name: "Patrimonio a coste al cierre de cada año" });
  await expect(table.getByRole("columnheader", { name: "Total" })).toBeVisible();
  await expect(
    table.getByRole("row", { name: new RegExp(`^${new Date().getFullYear()}\\*`) }),
  ).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "annual-net-worth"), fullPage: true });
});
