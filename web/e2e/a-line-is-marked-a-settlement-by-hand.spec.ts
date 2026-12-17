import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026") and as a card purchase's
// text carries it ("2026-12-08").
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(new Date());
const isoDay = day.split("/").reverse().join("-");

/** A made-up Openbank account statement in the exact shape the bank exports it, abridged: an
 * HTML table with an .xls extension in ISO-8859-1, an empty cell after each one with data. */
function openbankAccountFile(text: string, amount: string): Buffer {
  const cell = (value: string) =>
    `<td id="TDListadoBorderBottom" align="center"><font id="CuerpoDetalle">${value}</font></td><td id="TDListadoBorderBottom" />`;
  const header = ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"]
    .map((name) => `<td id="TDSeparadorInicial" /><td><font><b>${name}</b></font></td>`)
    .join("");
  return Buffer.from(
    `<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="es" lang="es"><head><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1" /></head><body><table>` +
      `<tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedRight"><font id="CabeceraFechaDescarga">Fecha de descarga: <b>${day} 9:30h</b></font></td></tr>` +
      `<tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft">Titular:</td><td><b>LÓPEZ GARCÍA ANA</b></td></tr>` +
      `<tr>${header}</tr>` +
      `<tr><td id="TDSeparadorInicial" />${cell(day)}${cell(day)}${cell(text.padEnd(100))}${cell(amount)}${cell("1.234,56")}</tr>` +
      "</table></body></html>",
    "latin1",
  );
}

// Both screen sizes share one store and may run at once: each has a line of its own.
test("a line the owner marks as a settlement by hand leaves the Reconciliation list and its expense is gone", async ({
  page,
  request,
}, testInfo) => {
  const size = testInfo.project.name;
  const text = `CARGO POR SERVICIO ${size.toUpperCase()}`;
  const amount = size === "iphone" ? "-21,93" : "-34,17";
  const uploaded = await request.post("/api/statements", {
    data: {
      files: [
        {
          name: `cargo-${size}.xls`,
          content: openbankAccountFile(text, amount).toString("base64"),
        },
      ],
    },
  });
  expect(uploaded.ok()).toBeTruthy();
  // Its expense is deleted, so the line stays without a movement, as the screen lists it.
  const { files } = await uploaded.json();
  expect(files[0].movements_created).toHaveLength(1);
  const deleted = await request.delete(`/api/movements/${files[0].movements_created[0]}`);
  expect(deleted.ok()).toBeTruthy();

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await page.getByLabel("Mes").fill(isoDay.slice(0, 7));
  const lines = page
    .getByRole("region", { name: "Openbank", exact: true })
    .getByRole("list", { name: "Líneas sin movimiento de Openbank" });
  const row = lines.getByRole("listitem").filter({ hasText: text });
  await expect(row).toBeVisible();
  await page.screenshot({
    path: screenshot(testInfo, "reconciliation-mark-a-line"),
    fullPage: true,
  });

  await row.getByRole("button", { name: "Es una liquidación" }).click();
  await expect(row).toHaveCount(0);
  await page.screenshot({
    path: screenshot(testInfo, "reconciliation-line-marked"),
    fullPage: true,
  });
});
