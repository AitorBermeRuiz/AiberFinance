import type { Page } from "@playwright/test";
import { hold, openbankAccountFile, statementDay } from "./service.ts";
import { expect, test } from "./test.ts";

const minute = 60_000;

/** Puts how long the web waits for an answer on the test's clock, which leaves
 * AbortSignal.timeout on the real one: page.clock.fastForward then makes the wait pass. */
async function waitOnTheTestsClock(page: Page) {
  await page.addInitScript(() => {
    AbortSignal.timeout = (ms) => {
      const waited = new AbortController();
      setTimeout(() => waited.abort(new DOMException("too long", "TimeoutError")), ms);
      return waited.signal;
    };
  });
}

const open = (page: Page, screen: string) =>
  page.getByRole("navigation", { name: "Pantallas" }).getByRole("button", { name: screen }).click();

const choose = (page: Page, name: string, text: string, amount: string) =>
  page.getByLabel("Ficheros del banco").setInputFiles({
    name,
    mimeType: "application/vnd.ms-excel",
    buffer: openbankAccountFile([
      `COMPRA EN ${text}, CON LA TARJETA : 0000000000000000 EL ${statementDay}`,
      amount,
    ]),
  });

const uploadedNow = (page: Page) => page.getByRole("list", { name: "Subidos ahora" });
const uploadedSoFar = (page: Page) => page.getByRole("list", { name: "Extractos subidos" });

test("an upload that outlasts the usual wait says it is under way, and then its summary", async ({
  page,
}) => {
  await waitOnTheTestsClock(page);
  await page.goto("/");
  await open(page, "Subir extracto");
  const upload = await hold(page, "**/api/statements", "POST");
  await choose(page, "lento.xls", "TIENDA LENTA", "-8,41");
  await expect.poll(() => upload.asked).toBe(1);

  await page.clock.fastForward(5 * minute);

  await expect(page.getByRole("main").getByRole("status")).toHaveText(
    "Subiendo. Si sales de esta pantalla, no verás el resumen.",
  );
  await expect(page.getByLabel("Ficheros del banco")).toBeDisabled();
  upload.release();
  await expect(uploadedNow(page)).toContainText(
    "Subido lento.xls a Openbank: 1 línea leída, 0 juntadas y 1 movimiento nuevo.",
  );
  await expect(uploadedSoFar(page)).toContainText("lento.xls");
  await expect(page.getByText("Subiendo")).toHaveCount(0);
});

test("the other screens say why nothing can be changed during an upload, and the list has it at the end", async ({
  page,
}) => {
  await page.goto("/");
  await open(page, "Subir extracto");
  const upload = await hold(page, "**/api/statements", "POST");
  await choose(page, "aparte.xls", "TIENDA APARTE", "-8,43");
  await expect.poll(() => upload.asked).toBe(1);

  await open(page, "Bandeja");
  await expect(page.getByRole("status").filter({ hasText: "Subiendo extractos" })).toHaveText(
    "Subiendo extractos Puede tardar unos minutos. Hasta que termine no se puede cambiar nada.",
  );
  await open(page, "Subir extracto");
  // The list as it was: read before the upload ended.
  await expect(uploadedSoFar(page)).toBeVisible();
  await expect(uploadedSoFar(page)).not.toContainText("aparte.xls");

  upload.release();
  await expect(uploadedSoFar(page)).toContainText("aparte.xls");
});

test("an upload given up is not said to have failed, but how to check it", async ({ page }) => {
  await waitOnTheTestsClock(page);
  await page.goto("/");
  await open(page, "Subir extracto");
  const upload = await hold(page, "**/api/statements", "POST");
  await choose(page, "perdido.xls", "TIENDA PERDIDA", "-8,47");
  await expect.poll(() => upload.asked).toBe(1);

  await page.clock.fastForward(10 * minute);

  const status = page.getByRole("main").getByRole("status");
  await expect(status).toContainText("No se sabe si la subida ha terminado");
  await expect(status).toContainText("mira «Extractos subidos»");
  await expect(status).not.toContainText("No se han podido subir");
});

test("a change that is not an upload is still given up after the usual wait", async ({ page }) => {
  await waitOnTheTestsClock(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
  await page.getByLabel("Importe").fill("5,29");
  await page.getByLabel("Concepto").fill("Sin respuesta");
  await page.getByLabel("Categoría").selectOption("Otros");
  const entries = await hold(page, "**/api/movements");
  await page.getByRole("button", { name: "Apuntar", exact: true }).click();
  await expect.poll(() => entries.asked).toBe(1);

  await page.clock.fastForward(15_000);

  await expect(page.getByRole("main").getByRole("status")).toHaveText("No se ha podido apuntar.");
});
