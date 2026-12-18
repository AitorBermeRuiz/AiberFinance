import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openbankAccountFile } from "./service.ts";

// Today in Madrid, as the statement writes its days ("08/12/2026") and as a card purchase's
// text carries it ("2026-12-08").
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(new Date());
const isoDay = day.split("/").reverse().join("-");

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
      buffer: openbankAccountFile([line, `-${paid}`]),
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
