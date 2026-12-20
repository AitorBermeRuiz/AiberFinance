import { screenshot } from "./screenshot.ts";
import { capturePurchase, openbankAccountFile } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026") and as a card purchase's
// text carries it ("2026-12-08").
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(NOW);
const isoDay = day.split("/").reverse().join("-");

test("an Openbank statement is uploaded, its line joins the captured purchase, and a file that is none is refused", async ({
  page,
  request,
}, testInfo) => {
  const merchant = "TIENDA EXTRACTO";
  const paid = "13,57";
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
      name: "extracto.xls",
      mimeType: "application/vnd.ms-excel",
      buffer: openbankAccountFile([line, `-${paid}`]),
    },
    {
      name: "notas.txt",
      mimeType: "text/plain",
      buffer: Buffer.from("Lista de la compra"),
    },
  ]);

  const answered = page.getByRole("list", { name: "Subidos ahora" }).getByRole("listitem");
  await expect(answered.filter({ hasText: "extracto.xls" })).toContainText(
    "Subido extracto.xls a Openbank: 1 línea leída, 1 juntada y 0 movimientos nuevos.",
  );
  await expect(answered.filter({ hasText: "notas.txt" })).toContainText(
    "No se reconoce este fichero como un extracto de un banco conocido.",
  );
  const uploaded = page.getByRole("list", { name: "Extractos subidos" }).getByRole("listitem");
  await expect(uploaded.filter({ hasText: "extracto.xls" })).toContainText("Openbank");
  await expect(uploaded.filter({ hasText: "extracto.xls" })).toContainText(`hasta el ${day}`);
  // No long number of the file is shown.
  await expect(page.getByRole("main")).not.toContainText("4000123456789010");
  await page.screenshot({ path: screenshot(testInfo, "upload-statement"), fullPage: true });
});
