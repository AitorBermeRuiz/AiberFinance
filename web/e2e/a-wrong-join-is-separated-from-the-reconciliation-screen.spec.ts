import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase } from "./service.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026") and as a card purchase's
// text carries it ("2026-12-08"), and its month.
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(new Date());
const isoDay = day.split("/").reverse().join("-");
const thisMonth = isoDay.slice(0, 7);

/** A made-up Openbank account statement of one line, in the shape the bank exports it,
 * abridged: an HTML table in ISO-8859-1, an empty cell after each one with data. */
function openbankAccountFile(text: string, amount: string): string {
  const cell = (value: string) =>
    `<td id="TDListadoBorderBottom"><font id="CuerpoDetalle">${value}</font></td><td id="TDListadoBorderBottom" />`;
  const header = ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"]
    .map((name) => `<td id="TDSeparadorInicial" /><td><font><b>${name}</b></font></td>`)
    .join("");
  return Buffer.from(
    `<html><body><table><tr><td>Fecha de descarga: <b>${day} 9:30h</b></td></tr><tr>${header}</tr>` +
      `<tr><td id="TDSeparadorInicial" />${cell(day)}${cell(day)}${cell(text.padEnd(100))}${cell(amount)}${cell("2.381,19")}</tr>` +
      "</table></body></html>",
    "latin1",
  ).toString("base64");
}

test("a purchase its statement line joined with another amount says so on the Reconciliation screen, and Separar gives it back its notice amount", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store and may run at once: each buys at its own merchant, and
  // its line, with a tip, names that merchant on the debit card **0000.
  const size = testInfo.project.name;
  const merchant = `BAR PROPINA ${size.toUpperCase()}`;
  const [paid, charged] = size === "iphone" ? ["16,23", "-18,23"] : ["27,34", "-29,84"];
  await capturePurchase(request, merchant, paid);
  const line = `Apple pay: COMPRA EN ${merchant}, CON LA TARJETA : 4000123456780000 EL ${isoDay}`;
  const uploaded = await request.post("/api/statements", {
    data: { files: [{ name: `propina-${size}.xls`, content: openbankAccountFile(line, charged) }] },
  });
  expect((await uploaded.json()).files[0]).toMatchObject({ lines_joined: 1 });

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await page.getByLabel("Mes").fill(thisMonth);
  const corrected = page
    .getByRole("list", { name: "Importes corregidos de Openbank" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  await expect(corrected).toContainText(`${charged.slice(1)} €`);
  await expect(corrected).toContainText(`importe corregido, el aviso decía -${paid} €`);
  await page.screenshot({ path: screenshot(testInfo, "corrected-amount"), fullPage: true });

  await corrected.getByRole("button", { name: "Separar" }).click();

  await expect(page.getByRole("status").first()).toContainText(
    `Separada la línea del extracto de ${merchant}`,
  );
  await expect(corrected).toHaveCount(0);
  // The line is a movement of its own now, pending, and the purchase has no line any more.
  await expect(page.getByRole("list", { name: "Movimientos sin línea de Openbank" })).toContainText(
    merchant,
  );
  await page.screenshot({ path: screenshot(testInfo, "separated"), fullPage: true });
});
