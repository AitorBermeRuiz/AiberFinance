import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { statementDay } from "./service.ts";
import { expect, test } from "./test.ts";

type Line = [day: string, text: string, amount: string, balance: string];
// The demo's accounts start on 01/11/2026. Newest first, as the bank writes them.
const wanted: Line = [statementDay, "CARGO PAPELERIA INVENTADA", "-13,07", "986,93"];
const october: Line = ["31/10/2026", "CARGO LIBRERIA INVENTADA", "-17,29", "1.000,00"];
const september: Line = ["20/09/2026", "CARGO FERRETERIA INVENTADA", "-19,31", "1.017,29"];

/** A made-up Openbank account statement in the shape the bank exports it, abridged. */
function statement(name: string, ...lines: Line[]) {
  const cells = (values: string[]) =>
    values.map((value) => `<td /><td><font>${value}</font></td>`).join("");
  const rows = [
    ["Fecha Operación", "Fecha Valor", "Concepto", "Importe", "Saldo"],
    ...lines.map(([day, ...rest]) => [day, day, ...rest]),
  ];
  const table = rows.map((row) => `<tr>${cells(row)}</tr>`).join("");
  const head = `<tr><td>Fecha de descarga: <b>${statementDay} 9:30h</b></td></tr>`;
  return {
    name,
    mimeType: "application/vnd.ms-excel",
    buffer: Buffer.from(`<html><body><table>${head}${table}</table></body></html>`, "latin1"),
  };
}

async function openUpload(page: Page) {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
}

const LOAD = { name: "Cargar también lo anterior" };

test("a statement leaves out what is from before the start date, says so, and loads it when asked", async ({
  page,
}, testInfo) => {
  await openUpload(page);
  const files = page.getByRole("list", { name: "Subidos ahora" }).locator("> li");
  await page
    .getByLabel("Ficheros del banco")
    .setInputFiles([
      statement("largo.xls", wanted, october, september),
      { name: "notas.txt", mimeType: "text/plain", buffer: Buffer.from("Lista de la compra") },
    ]);

  const file = files.filter({ hasText: "largo.xls" });
  await expect(file).toContainText(
    "Subido largo.xls a Openbank: 3 líneas leídas, 0 juntadas y 1 movimiento nuevo. " +
      "2 líneas anteriores al 1 de noviembre de 2026, descartadas.",
  );
  await expect(file).toContainText("2 anteriores al arranque, descartadas");
  await expect(files.filter({ hasText: "notas.txt" }).getByRole("button", LOAD)).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "upload-before-start"), fullPage: true });

  await file.getByRole("button", LOAD).click();

  await expect(file).toContainText(
    "Subido largo.xls a Openbank: 3 líneas leídas, 1 ya subida, 0 juntadas y 2 movimientos nuevos.",
  );
  await expect(file).not.toContainText("descartadas");
  await expect(file.getByRole("button", LOAD)).toHaveCount(0);
  // The other file keeps what became of it.
  await expect(files.filter({ hasText: "notas.txt" })).toContainText("No se reconoce este fichero");
});

test("a statement with nothing from the start date on is not uploaded until asked", async ({
  page,
}, testInfo) => {
  await openUpload(page);
  const file = page.getByRole("list", { name: "Subidos ahora" }).locator("> li");
  await page
    .getByLabel("Ficheros del banco")
    .setInputFiles(statement("antiguo.xls", october, september));

  await expect(file).toContainText(
    "Las 2 líneas del fichero son anteriores al 1 de noviembre de 2026, el día de arranque de " +
      "Openbank: no se ha subido nada.",
  );
  await expect(page.getByRole("heading", { name: "Extracto no subido" })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "upload-all-before"), fullPage: true });

  // The service cannot be reached: it says so there, and the same button tries again.
  await page.route("**/api/statements", (route) =>
    route.request().method() === "POST" ? route.abort() : route.continue(),
  );
  await file.getByRole("button", LOAD).click();
  await expect(file.getByRole("status")).toContainText("No se sabe si la subida ha terminado");
  await page.unroute("**/api/statements");
  await file.getByRole("button", LOAD).click();

  await expect(file).toContainText("2 líneas leídas, 0 juntadas y 2 movimientos nuevos.");
  await expect(page.getByRole("heading", { name: "1 extracto subido" })).toBeVisible();
});
