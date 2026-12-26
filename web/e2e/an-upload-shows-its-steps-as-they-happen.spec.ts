import type { Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { hold, openbankAccountFile, statementDay } from "./service.ts";
import { expect, test } from "./test.ts";

const isoDay = statementDay.split("/").reverse().join("-");
const statement = (name: string, merchant: string, amount: string) => ({
  name,
  mimeType: "application/vnd.ms-excel",
  buffer: openbankAccountFile([
    `COMPRA EN ${merchant}, CON LA TARJETA : 0000000000000000 EL ${isoDay}`,
    amount,
  ]),
});
const newFormat = {
  name: "nuevo.csv",
  mimeType: "text/csv",
  buffer: Buffer.from(
    "Banco Pasos;Extracto\nFecha P;Concepto P;Importe P;Saldo P\n" +
      `${statementDay};COMPRA TIENDA PASOS;-8,59;903,70`,
  ),
};

const openUpload = async (page: Page) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
};
const step = (page: Page, file: string, name: string) =>
  page
    .getByRole("listitem")
    .filter({ hasText: file })
    .getByRole("listitem")
    .filter({ has: page.getByRole("heading", { name }) });

const waiting = {
  file_name: "segundo.xls",
  step: "waiting",
  outcome: null,
  detail: null,
  template: null,
  asked_columns: false,
  columns: null,
  lines_read: null,
  lines_new: null,
  expenses: { total: 0, asked: 0, failed: 0 },
  payments: { total: 0, asked: 0, failed: 0 },
  lines_joined: null,
  movements_created: null,
};

test("the panel follows the service while an upload goes on, and keeps the steps with the summary", async ({
  page,
}, testInfo) => {
  const first = {
    ...waiting,
    file_name: "primero.xls",
    step: "classifying",
    template: "Openbank, cuenta",
    lines_read: 9,
    lines_new: 7,
    expenses: { total: 4, asked: 1, failed: 0 },
  };
  await page.route("**/api/statements/under-way", (route) =>
    route.fulfill({ json: { files: [first, waiting] } }),
  );
  await openUpload(page);
  const upload = await hold(page, "**/api/statements", "POST");
  await page
    .getByLabel("Ficheros del banco")
    .setInputFiles([
      statement("primero.xls", "TIENDA PRIMERA", "-8,11"),
      statement("segundo.xls", "TIENDA SEGUNDA", "-8,13"),
    ]);

  await expect(page.getByRole("heading", { name: "Subiendo el 1 de 2" })).toBeVisible();
  const classifying = step(page, "primero.xls", "Clasificación");
  await expect(classifying).toContainText("7 líneas nuevas y 2 ya subidas");
  await expect(classifying).toContainText("Categorías con la IA: 1 de 4");
  await expect(classifying.getByRole("img", { name: "en marcha" })).toBeVisible();
  // The template is known: the AI is not asked for the columns.
  await expect(step(page, "primero.xls", "Plantilla")).toHaveText("PlantillaOpenbank, cuenta");
  await expect(page.getByRole("listitem").filter({ hasText: "segundo.xls" })).toContainText(
    "En espera",
  );
  await page.screenshot({ path: screenshot(testInfo, "upload-steps"), fullPage: true });

  first.expenses = { total: 4, asked: 3, failed: 0 };
  await expect(classifying).toContainText("Categorías con la IA: 3 de 4");

  upload.release();
  await expect(page.getByRole("heading", { name: "2 extractos subidos" })).toBeVisible();
  await expect(step(page, "primero.xls", "Guardado")).toContainText("1 movimiento nuevo");
  await expect(page.getByRole("list", { name: "Subidos ahora" })).toContainText(
    "Subido primero.xls a Openbank: 1 línea leída",
  );
});

test("a new format waits at its reading for the owner, and its steps go on once approved", async ({
  page,
}, testInfo) => {
  await openUpload(page);
  await page.getByLabel("Ficheros del banco").setInputFiles(newFormat);

  await expect(page.getByRole("heading", { name: "Revisa lo leído para seguir" })).toBeVisible();
  const template = step(page, "nuevo.csv", "Plantilla");
  await expect(template).toContainText("Ninguna plantilla guardada lo lee");
  await expect(template).toContainText("Importe en «Importe P»");
  await expect(step(page, "nuevo.csv", "Lectura")).toContainText("Falta tu visto bueno");
  await page.screenshot({ path: screenshot(testInfo, "upload-steps-review"), fullPage: true });

  const approval = await hold(page, "**/api/statements/previews/*/accept");
  await page.getByRole("button", { name: "Aprobar y subir" }).click();
  // The button is at the foot of the form: the steps come back into sight.
  const underWay = page.getByRole("heading", { name: "Subiendo 1 extracto" });
  await expect(underWay).toBeInViewport();
  await expect(page.getByText("Falta tu visto bueno")).toHaveCount(0);
  approval.release();

  await expect(page.getByRole("heading", { name: "1 extracto subido" })).toBeVisible();
  await expect(template).toContainText("Guardada como «Banco Pasos, cuenta»");
  await expect(step(page, "nuevo.csv", "Guardado")).toContainText("1 movimiento nuevo");
});

test("a file that is no statement stops at its template, and the other goes on", async ({
  page,
}, testInfo) => {
  await openUpload(page);
  await page
    .getByLabel("Ficheros del banco")
    .setInputFiles([
      { name: "notas.txt", mimeType: "text/plain", buffer: Buffer.from("lista de la compra") },
      statement("bueno.xls", "TIENDA BUENA", "-8,17"),
    ]);

  await expect(page.getByRole("heading", { name: "1 extracto subido y 1 no" })).toBeVisible();
  const template = step(page, "notas.txt", "Plantilla");
  await expect(template.getByRole("img", { name: "no se ha podido" })).toBeVisible();
  await expect(step(page, "bueno.xls", "Guardado")).toContainText("1 movimiento nuevo");
  await page.screenshot({ path: screenshot(testInfo, "upload-steps-refused"), fullPage: true });
});

test("while an upload goes on, a file refused says why and one to approve waits for the others", async ({
  page,
}) => {
  const refused = {
    ...waiting,
    file_name: "malo.xls",
    step: "reading",
    outcome: "refused",
    detail: "No se ha podido leer la línea 2 del fichero.",
    template: "Openbank, cuenta",
  };
  const review = {
    ...waiting,
    file_name: "nuevo.csv",
    step: "reading",
    outcome: "needs_review",
    asked_columns: true,
    columns: { booking_date: "Fecha", text: "Concepto", amount: "Importe" },
    lines_read: 3,
  };
  await page.route("**/api/statements/under-way", (route) =>
    route.fulfill({ json: { files: [refused, review, waiting] } }),
  );
  await openUpload(page);
  const upload = await hold(page, "**/api/statements", "POST");
  await page
    .getByLabel("Ficheros del banco")
    .setInputFiles(statement("segundo.xls", "TIENDA TERCERA", "-8,23"));

  await expect(page.getByRole("heading", { name: "Subiendo el 3 de 3" })).toBeVisible();
  await expect(page.getByText("No se ha podido leer la línea 2 del fichero.")).toBeVisible();
  await expect(page.getByText("Por revisar al terminar")).toBeVisible();
  upload.release();
  await expect(page.getByRole("heading", { name: "1 extracto subido" })).toBeVisible();
});

test("an upload whose steps cannot be read still ends in its summary", async ({ page }) => {
  await page.route("**/api/statements/under-way", (route) =>
    route.fulfill({ status: 500, body: "" }),
  );
  await openUpload(page);
  const upload = await hold(page, "**/api/statements", "POST");
  await page
    .getByLabel("Ficheros del banco")
    .setInputFiles(statement("ciego.xls", "TIENDA CIEGA", "-8,19"));

  await expect(page.getByRole("heading", { name: "Subiendo", exact: true })).toBeVisible();
  upload.release();

  await expect(page.getByRole("list", { name: "Subidos ahora" })).toContainText(
    "Subido ciego.xls a Openbank",
  );
});
