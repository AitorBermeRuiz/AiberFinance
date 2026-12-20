import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { expect, NOW, test } from "./test.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026"), and six days before, the
// day of the movements a statement downloaded today has passed by five days.
const madrid = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Madrid" });
const isoToday = madrid.format(NOW);
const today = isoToday.split("-").reverse().join("/");
const sixDaysAgo = new Date(`${isoToday}T12:00:00Z`);
sixDaysAgo.setUTCDate(sixDaysAgo.getUTCDate() - 6);
const isoSixDaysAgo = sixDaysAgo.toISOString().slice(0, 10);

/** A made-up Openbank account statement of one line, in the shape the bank exports it,
 * abridged: an HTML table in ISO-8859-1, an empty cell after each one with data. */
function openbankAccountFile(text: string, amount: string): string {
  const cell = (value: string) =>
    `<td id="TDListadoBorderBottom"><font id="CuerpoDetalle">${value}</font></td><td id="TDListadoBorderBottom" />`;
  const header = ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"]
    .map((name) => `<td id="TDSeparadorInicial" /><td><font><b>${name}</b></font></td>`)
    .join("");
  return Buffer.from(
    `<html><body><table><tr><td>Fecha de descarga: <b>${today} 9:30h</b></td></tr><tr>${header}</tr>` +
      `<tr><td id="TDSeparadorInicial" />${cell(today)}${cell(today)}${cell(text.padEnd(100))}${cell(amount)}${cell("1.877,41")}</tr>` +
      "</table></body></html>",
    "latin1",
  ).toString("base64");
}

function unmatched(page: Page, memo: string) {
  return page
    .getByRole("list", { name: "Movimientos sin línea de Openbank" })
    .getByRole("listitem")
    .filter({ hasText: memo });
}

test("a movement still without a line five days after the statement is deleted, joined with its line by hand or moved to its account from the Reconciliation screen", async ({
  page,
  request,
}, testInfo) => {
  // Both screen sizes share one store and may run at once: each enters movements and a line of
  // its own texts and amounts.
  const size = testInfo.project.name.toUpperCase();
  const cents = size === "IPHONE" ? [-1913, -2027, -2131] : [-1949, -2053, -2167];
  const [never, joined, moved] = [`NUNCA ${size}`, `JUNTAR ${size}`, `MOVER ${size}`] as const;
  for (const [memo, amount_cents] of [
    [never, cents[0]],
    [joined, cents[1]],
    [moved, cents[2]],
  ] as const) {
    const entered = await request.post("/api/movements", {
      data: { account: "Openbank", amount_cents, date: isoSixDaysAgo, memo },
    });
    expect(entered.ok()).toBe(true);
  }
  // The bank charged it today, for a little more.
  const lineText = `CARGO TALLER ${size}`;
  const uploaded = await request.post("/api/statements", {
    data: {
      files: [{ name: `taller-${size}.xls`, content: openbankAccountFile(lineText, "-21,07") }],
    },
  });
  expect((await uploaded.json()).files[0]).toMatchObject({ outcome: "imported" });

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Cuadre" })
    .click();
  await page.getByLabel("Mes").fill(isoSixDaysAgo.slice(0, 7));
  for (const memo of [never, joined, moved]) {
    await expect(unmatched(page, memo)).toContainText("Sin línea cinco días después del extracto");
  }
  await page.screenshot({ path: screenshot(testInfo, "without-line-flagged"), fullPage: true });
  const status = page.getByRole("status").first();

  await unmatched(page, never).getByRole("button", { name: "No existió" }).click();
  await expect(status).toContainText(`Borrado ${never}`);
  await expect(unmatched(page, never)).toHaveCount(0);

  const line = unmatched(page, joined).getByLabel("Línea");
  const value = await line.locator("option", { hasText: lineText }).getAttribute("value");
  await line.selectOption(value ?? "");
  await unmatched(page, joined).getByRole("button", { name: "Juntar" }).click();
  await expect(status).toContainText(`Juntado ${joined}`);
  await expect(unmatched(page, joined)).toHaveCount(0);

  await unmatched(page, moved).getByLabel("Otra cuenta").selectOption("Efectivo");
  await unmatched(page, moved).getByRole("button", { name: "Mover" }).click();
  await expect(status).toContainText(`Movido a Efectivo ${moved}`);
  await expect(unmatched(page, moved)).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "without-line-decided"), fullPage: true });
});
