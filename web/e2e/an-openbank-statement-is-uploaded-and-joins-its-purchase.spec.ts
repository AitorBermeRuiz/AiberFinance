import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase } from "./service.ts";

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

test("an Openbank statement is uploaded, its line joins the captured purchase, and a file that is none is refused", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store and may run at once: each buys at its own merchant and
  // amount, so its line joins its own purchase.
  const size = testInfo.project.name;
  const merchant = `TIENDA EXTRACTO ${size.toUpperCase()}`;
  const paid = size === "iphone" ? "13,57" : "24,68";
  await capturePurchase(request, merchant, paid);
  const line = `Apple pay: COMPRA EN ${merchant}, CON LA TARJETA : 4000123456789010 EL ${isoDay}`;

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  await expect(page.getByRole("heading", { name: "Subir extracto" })).toBeVisible();

  await page.getByLabel("Ficheros del banco").setInputFiles([
    {
      name: `extracto-${size}.xls`,
      mimeType: "application/vnd.ms-excel",
      buffer: openbankAccountFile(line, `-${paid}`),
    },
    {
      name: `notas-${size}.txt`,
      mimeType: "text/plain",
      buffer: Buffer.from("Lista de la compra"),
    },
  ]);

  const answered = page.getByRole("list", { name: "Subidos ahora" }).getByRole("listitem");
  await expect(answered.filter({ hasText: `extracto-${size}.xls` })).toContainText(
    `Subido extracto-${size}.xls a Openbank: 1 línea leída, 1 juntada y 0 movimientos nuevos.`,
  );
  await expect(answered.filter({ hasText: `notas-${size}.txt` })).toContainText(
    "No se reconoce este fichero como un extracto de un banco conocido.",
  );
  const uploaded = page.getByRole("list", { name: "Extractos subidos" }).getByRole("listitem");
  await expect(uploaded.filter({ hasText: `extracto-${size}.xls` })).toContainText(`Openbank`);
  await expect(uploaded.filter({ hasText: `extracto-${size}.xls` })).toContainText(
    `hasta el ${day}`,
  );
  // No long number of the file is shown.
  await expect(page.getByRole("main")).not.toContainText("4000123456789010");
  await page.screenshot({ path: screenshot(testInfo, "upload-statement"), fullPage: true });
});
