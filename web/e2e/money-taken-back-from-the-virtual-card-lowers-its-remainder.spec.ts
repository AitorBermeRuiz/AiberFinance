import type { APIRequestContext, Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { euros } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026") and the month picker takes it.
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(NOW);
const month = day.split("/").reverse().slice(0, 2).join("-");
const inSpanish = (cents: number) =>
  (cents / 100).toLocaleString("es-ES", { minimumFractionDigits: 2, useGrouping: "always" });

/** A made-up Openbank account statement in the shape the bank exports it, abridged: an HTML
 * table with an .xls extension in ISO-8859-1, an empty cell after each one with data. The
 * lines are given oldest first and written newest first, each with the balance after it. */
function openbankAccountFile(before: number, lines: [text: string, cents: number][]): Buffer {
  const cell = (value: string) =>
    `<td id="TDListadoBorderBottom" align="center"><font id="CuerpoDetalle">${value}</font></td><td id="TDListadoBorderBottom" />`;
  const header = ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"]
    .map((name) => `<td id="TDSeparadorInicial" /><td><font><b>${name}</b></font></td>`)
    .join("");
  let balance = before;
  const rows = lines.map(([text, cents]) => {
    balance += cents;
    const cells = [day, day, text.padEnd(100), inSpanish(cents), inSpanish(balance)];
    return `<tr><td id="TDSeparadorInicial" />${cells.map(cell).join("")}</tr>`;
  });
  return Buffer.from(
    `<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="es" lang="es"><head><meta http-equiv="Content-Type" content="text/html; charset=iso-8859-1" /></head><body><table>` +
      `<tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedRight"><font id="CabeceraFechaDescarga">Fecha de descarga: <b>${day} 9:30h</b></font></td></tr>` +
      `<tr><td id="TDSeparadorInicial" /><td id="TDNoWrappedLeft">Titular:</td><td><b>LÓPEZ GARCÍA ANA</b></td></tr>` +
      `<tr>${header}</tr>${rows.reverse().join("")}</table></body></html>`,
    "latin1",
  );
}

/** Uploads the lines on top of the balance the bank must have for the equation to hold, as the
 * demo's newest purchases are in no statement yet; answers the movements they created and
 * what was left on the virtual card before. */
async function uploadLines(request: APIRequestContext, lines: [text: string, cents: number][]) {
  const read = await (await request.get(`/api/reconciliation?month=${month}`)).json();
  const [equation] = read.balance_equations;
  const before = equation.system_balance_cents + equation.unsettled_cents - equation.left_cents;
  const uploaded = await request.post("/api/statements", {
    data: {
      files: [
        {
          name: "cuenta.xls",
          content: openbankAccountFile(before, lines).toString("base64"),
        },
      ],
    },
  });
  expect(uploaded.ok()).toBeTruthy();
  const [file] = (await uploaded.json()).files;
  return { created: file.movements_created as number[], left: equation.left_cents as number };
}

async function openReconciliation(page: Page) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await page.getByLabel("Mes").fill(month);
}

test("money taken back from the virtual card creates no movement and lowers what is left on it", async ({
  page,
  request,
}, testInfo) => {
  const [loaded, back] = [4125, 1783]; // cents
  const { created, left } = await uploadLines(request, [
    ["CARGA TARJETA VIRTUAL PREPAGO", -loaded],
    ["DESCARGA TARJETA PREPAGO", back],
  ]);
  expect(created).toEqual([]);

  await openReconciliation(page);

  const whole = page.getByRole("region", { name: "Saldo entero de Openbank" });
  await expect(whole).toContainText(
    `cargado ${euros(loaded)}, devuelto a la cuenta ${euros(back)}, gastado`,
  );
  await expect(
    whole.getByRole("listitem").filter({ hasText: "Más lo que queda en la tarjeta virtual" }),
  ).toContainText(euros(left + loaded - back));
  await expect(whole.getByRole("status")).toHaveText("La cuenta sale");
  await page.screenshot({
    path: screenshot(testInfo, "reconciliation-money-taken-back"),
    fullPage: true,
  });
});

test("a line of money that came in is marked as taken back from the virtual card, not as a top-up", async ({
  page,
  request,
}, testInfo) => {
  const text = "ABONO POR SERVICIO";
  const { created } = await uploadLines(request, [[text, 2193]]);
  // Its movement is deleted, so the line stays without one, as the screen lists it.
  expect(created).toHaveLength(1);
  expect((await request.delete(`/api/movements/${created[0]}`)).ok()).toBeTruthy();

  await openReconciliation(page);
  const row = page
    .getByRole("list", { name: "Líneas sin movimiento de Openbank" })
    .getByRole("listitem")
    .filter({ hasText: text });
  await expect(row).toBeVisible();
  await page.screenshot({
    path: screenshot(testInfo, "reconciliation-mark-money-taken-back"),
    fullPage: true,
  });

  await row.getByRole("button", { name: "Es una descarga de la tarjeta virtual" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: "Marcada como descarga de la tarjeta virtual" }),
  ).toBeVisible();
  await expect(row).toHaveCount(0);
  await expect(page.getByRole("region", { name: "Saldo entero de Openbank" })).toContainText(
    `devuelto a la cuenta ${euros(2193)}`,
  );
});
