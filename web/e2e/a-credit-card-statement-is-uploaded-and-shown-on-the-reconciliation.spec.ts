import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { captureNotice, today } from "./service.ts";

// Today in Madrid, as the card file writes a day ("08-12-2026") and as the month picker does.
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" })
  .format(new Date())
  .replaceAll("/", "-");
const month = day.split("-").reverse().slice(0, 2).join("-");

/** A made-up Openbank credit card statement in the shape the bank exports it, abridged: an
 * HTML table with an .xls extension in ISO-8859-1, a header with its figures, a row per line
 * and a closing Total row. */
function openbankCardFile(lines: [merchant: string, amount: string][], total: string): Buffer {
  const cells = (...values: string[]) =>
    `<tr><td />${values.map((value) => `<td>${value}</td><td />`).join("")}</tr>`;
  const rows = [
    cells(`Fecha descarga: <b>${day.replaceAll("-", "/")} 09:30h</b>`),
    cells("L&iacute;mite:", "500,00 EUR"),
    cells("Dispuesto:", "94,00 EUR"),
    cells("Disponible:", "406,00 EUR"),
    cells(
      "Fecha Operaci&oacute;n",
      "Hora",
      "Concepto",
      "Situaci&oacute;n",
      "Localidad",
      "Importe",
      "Divisa",
    ),
    ...lines.map(([merchant, amount]) =>
      cells(day, "00:00", merchant, "LIQUIDADO", "MADRID", amount, "EUR"),
    ),
    cells("Total", total, "EUR"),
  ];
  return Buffer.from(`<html><body><table>${rows.join("")}</table></body></html>`, "latin1");
}

test("a credit card statement is uploaded, its line joins the card purchase, and the Reconciliation screen shows the card and the whole balance", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store and may run at once: each buys at its own merchants and
  // amounts, so its lines join its own purchases.
  const size = testInfo.project.name;
  const [first, second] = size === "iphone" ? [1305, 695] : [2435, 365]; // cents
  const euros = (cents: number) => (cents / 100).toFixed(2).replace(".", ",");
  const merchant = `TIENDA TARJETA ${size.toUpperCase()}`;
  await captureNotice(
    request,
    `Openbank info: pago con tu tarjeta **0001 el ${today} 00:00 por ${euros(first)} EUR en ${merchant}.`,
  );

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: `tarjeta-${size}.xls`,
    mimeType: "application/vnd.ms-excel",
    buffer: openbankCardFile(
      [
        [merchant.slice(0, 14), `-${euros(first)}`],
        [`OTRA TIENDA ${size.toUpperCase()}`.slice(0, 14), `-${euros(second)}`],
      ],
      `-${euros(first + second)}`,
    ),
  });
  const answered = page.getByRole("list", { name: "Subidos ahora" }).getByRole("listitem");
  await expect(answered.filter({ hasText: `tarjeta-${size}.xls` })).toContainText(
    "2 líneas leídas, 1 juntada y 1 movimiento nuevo",
  );

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await page.getByLabel("Mes").fill(month);
  const card = page.getByRole("region", { name: "Tarjeta de crédito" });
  await expect(
    card
      .getByRole("list", { name: "Comprobaciones de Tarjeta de crédito" })
      .getByRole("listitem")
      .filter({ hasText: "Las líneas suman el total del fichero" }),
  ).toContainText("Sí");
  await expect(page.getByRole("region", { name: "Saldo entero de Openbank" })).toContainText(
    "Saldo del banco",
  );
  // No long number of the file is shown.
  await expect(page.getByRole("main")).not.toContainText("4000");
  await page.screenshot({ path: screenshot(testInfo, "reconciliation-card"), fullPage: true });
});
