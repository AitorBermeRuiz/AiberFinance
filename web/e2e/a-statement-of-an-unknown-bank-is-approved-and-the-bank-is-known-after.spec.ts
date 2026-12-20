import { screenshot } from "./screenshot.ts";
import { expect, NOW, test } from "./test.ts";

// Today in Madrid, as a statement writes it ("16/12/2026").
const day = new Intl.DateTimeFormat("en-GB", { timeZone: "Europe/Madrid" }).format(NOW);

/** A made-up statement of an invented bank: semicolons, a title row with the bank's name, the
 * newest line first. */
function file(bank: string, merchant: string, amount: string, balance: string): Buffer {
  return Buffer.from(
    [
      `${bank};Extracto`,
      `Fecha ${bank};Concepto ${bank};Importe ${bank};Saldo ${bank}`,
      `${day};COMPRA ${merchant};-${amount};${balance}`,
    ].join("\n"),
  );
}

test("a statement of a format nobody knows is previewed, approved for an existing account, and the format's next file needs no approval", async ({
  page,
}, testInfo) => {
  const bank = "Banco Ejemplo";
  const merchant = "TIENDA NUEVA";
  const [amount, later] = ["14,67", "6,29"];

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "banco.csv",
    mimeType: "text/csv",
    buffer: file(bank, merchant, amount, "1003,70"),
  });

  const preview = page.getByRole("list", { name: "Vista previa de banco.csv" });
  await expect(preview).toContainText(`COMPRA ${merchant}`);
  await expect(preview).toContainText(`-${amount} €`);
  // The suggested account is the bank's name; this test takes an existing one.
  await expect(page.getByLabel("Nombre de la cuenta")).toHaveValue(bank);
  await page.screenshot({ path: screenshot(testInfo, "statement-preview"), fullPage: true });

  await page.getByRole("radio", { name: "Usar una cuenta que ya existe" }).check();
  await page.getByRole("combobox").selectOption("CaixaBank");
  const readAgain = page.waitForResponse(
    (r) => r.url().endsWith("/api/statements") && r.request().method() === "GET",
  );
  await page.getByRole("button", { name: "Aprobar y subir" }).click();
  const answered = page.getByRole("list", { name: "Subidos ahora" });
  await expect(answered).toContainText(
    "Subido banco.csv a CaixaBank: 1 línea leída, 0 juntadas y 1 movimiento nuevo.",
  );
  await page.screenshot({ path: screenshot(testInfo, "statement-approved"), fullPage: true });

  // The bank is known now: its next file is read with no preview to approve.
  // The picker is disabled while the approval's statements are read again: a file set then is lost.
  await readAgain;
  await expect(page.getByLabel("Ficheros del banco")).toBeEnabled();
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "banco-2.csv",
    mimeType: "text/csv",
    buffer: file(bank, `${merchant} OTRA`, later, "996,21"),
  });
  await expect(answered).toContainText(
    "Subido banco-2.csv a CaixaBank: 1 línea leída, 0 juntadas y 1 movimiento nuevo.",
  );
  await expect(page.getByRole("button", { name: "Aprobar y subir" })).toHaveCount(0);
});
