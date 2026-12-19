import { expect, test } from "@playwright/test";
import { recentChanges } from "./recent-changes.ts";
import { screenshot } from "./screenshot.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026").
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(new Date());

/** A made-up Openbank account statement in the exact shape the bank exports it, abridged: an
 * HTML table with an .xls extension in ISO-8859-1, an empty cell after each one with data. */
function openbankAccountFile(text: string, amount: string): Buffer {
  const cell = (value: string) =>
    `<td id="TDListadoBorderBottom"><font id="CuerpoDetalle">${value}</font></td><td id="TDListadoBorderBottom" />`;
  const header = ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"]
    .map((name) => `<td id="TDSeparadorInicial" /><td><font><b>${name}</b></font></td>`)
    .join("");
  return Buffer.from(
    `<html><body><table><tr><td>Fecha de descarga: <b>${day} 7:15h</b></td></tr><tr>${header}</tr>` +
      `<tr><td id="TDSeparadorInicial" />${cell(day)}${cell(day)}${cell(text.padEnd(100))}${cell(amount)}${cell("2.468,13")}</tr>` +
      "</table></body></html>",
    "latin1",
  );
}

test("a statement uploaded twice adds nothing the second time, its line with no movement is one in the inbox, and the second upload is undone from there", async ({
  page,
}, testInfo) => {
  // Both screen sizes share one store and may run at once: each uploads a line of its own, for an
  // amount no demo movement has, so it joins nothing and becomes a movement.
  const size = testInfo.project.name;
  const name = `dos-veces-${size}.xls`;
  const file = {
    name,
    mimeType: "application/vnd.ms-excel",
    buffer: openbankAccountFile(`BIZUM A FAVOR DE ANA L G CONCEPTO Dos veces ${size}`, "-1.111,07"),
  };
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  const answered = page.getByRole("list", { name: "Subidos ahora" });

  await page.getByLabel("Ficheros del banco").setInputFiles(file);
  const first = `Subido ${name} a Openbank: 1 línea leída, 0 juntadas y 1 movimiento nuevo.`;
  await expect(answered).toContainText(first);
  // Its balance does not follow the demo statement's last one: lines between them are missing.
  await expect(answered).toContainText("Falta un tramo del extracto entre el");
  // The new movement, proposed in a category, adds its 1.111,07 € to what it spent this month.
  await expect(answered.getByRole("list", { name: `Presupuesto tras ${name}` })).toContainText("→");
  await page.screenshot({ path: screenshot(testInfo, "upload-summary"), fullPage: true });
  // The answer shows before the list of files is read again, while the picker still waits.
  await expect(page.getByLabel("Ficheros del banco")).toBeEnabled();
  await page.getByLabel("Ficheros del banco").setInputFiles(file);
  const again = `Subido ${name} a Openbank: 1 línea leída, 1 ya subida, 0 juntadas y 0 movimientos nuevos.`;
  await expect(answered).toContainText(again);
  await expect(answered).toContainText("Nada cambia en el presupuesto.");

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Bandeja" })
    .click();
  // The Bizum sent, read from the line: pending, with its contact and memo, created once.
  const created = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: `Dos veces ${size}` });
  await expect(created).toHaveCount(1);
  await expect(created).toContainText("ANA L G");
  await expect(created).toContainText("-1.111,07");
  const changes = await recentChanges(page);
  await changes.filter({ hasText: again }).getByRole("button", { name: "Deshacer" }).click();
  await expect(page.getByRole("status").filter({ hasText: `Deshecho: ${again}` })).toBeVisible();
  // The first upload's line was held by the second: it is not undone under it.
  await changes.filter({ hasText: first }).getByRole("button", { name: "Deshacer" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "No se puede deshacer: un cambio posterior usa líneas de ese extracto." }),
  ).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "upload-statement-undone"), fullPage: true });
});
