import type { APIRequestContext, Browser, Locator, Page } from "@playwright/test";
import { captureNotice, openSettings } from "../e2e/service.ts";
import { expect, test } from "../e2e/test.ts";
import { open, plainNamesAndSalary, save } from "./demo.ts";
import { glideTo, hasFfmpeg, pause, press, record, scrollTo, showPointer } from "./record.ts";

// The images of docs/FEATURES.md that the README does not have.
test.beforeEach(({ request }) => plainNamesAndSalary(request));

const purchase = (day: string, paid: string, merchant: string) =>
  `Openbank info: pago con tu tarjeta **0000 el ${day} por ${paid} EUR en ${merchant}.`;

/** Saves that part of the screen, from its top down to that height. */
async function saveRegion(
  page: Page,
  browser: Browser,
  name: string,
  region: Locator,
  size: { height: number; width?: number },
) {
  await page.waitForLoadState("networkidle");
  const box = await region.boundingBox();
  if (!box) throw new Error(`nothing to show in ${name}`);
  await save(page, browser, name, 14, {
    ...box,
    width: size.width ?? box.width,
    height: Math.min(size.height, box.height),
  });
}

test.describe("stills", () => {
  test.use({ viewport: { width: 1280, height: 1000 } });

  test("entering a movement", async ({ page, browser }) => {
    await page.goto("/");
    await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
    await page.getByLabel("Importe").fill("3,50");
    await page.getByLabel("Concepto").fill("Café");
    await page.getByLabel("Categoría").selectOption("Ocio");
    await saveRegion(page, browser, "new-movement", page.locator(".screen"), {
      height: 560,
      width: 720,
    });
  });

  test("the questions of the inbox", async ({ page, browser, request }) => {
    await captureNotice(request, purchase("02/11 19:10", "29,90", "GIMNASIO EJEMPLO ES"));
    await captureNotice(request, purchase("02/12 19:05", "29,90", "GIMNASIO EJEMPLO ES"));
    const entered = await request.post("/api/movements", {
      data: {
        account: "Cuenta principal",
        amount_cents: -1357,
        date: "2026-12-16",
        memo: "Pan y dulces",
        category: "Alimentación",
      },
    });
    expect(entered.ok()).toBe(true);
    await captureNotice(request, purchase("16/12 11:40", "13,57", "PANADERIA EJEMPLO ES"));
    const announced = await request.post("/api/capture/notices", {
      data: {
        source: "openbank",
        raw_text:
          "Te informamos de que recibirás un cargo por importe de 87,43 EUR de TALLER EJEMPLO S.A. en tu cuenta acabada en  ***0000 el día 2026-12-28.",
      },
      headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
    });
    expect(await announced.json()).toMatchObject({ status: "advance_notice" });
    await page.goto("/");
    await open(page, "Bandeja");
    await saveRegion(page, browser, "questions", page.locator(".card").first(), { height: 560 });
  });

  test("the screens that one frame tells", async ({ page, browser }) => {
    await page.goto("/");
    const main = page.locator(".screen");

    await open(page, "Movimientos");
    await page.getByLabel("Mes").fill("2026-11");
    await page.getByLabel("Mes").blur();
    await page.getByLabel("Texto").fill("RESTAURANTE");
    await page
      .getByRole("list", { name: "Movimientos" })
      .getByRole("listitem")
      .filter({ hasText: "RESTAURANTE EJEMPLO ES" })
      .getByRole("button")
      .first()
      .click();
    await expect(page.getByRole("region", { name: "Detalle" })).toContainText("Extracto");
    await saveRegion(page, browser, "movements", main, { height: 760 });

    await open(page, "Piso");
    await page.getByLabel("Mes", { exact: true }).fill("2026-11");
    await page.getByLabel("Mes", { exact: true }).blur();
    await expect(page.getByRole("heading", { name: "noviembre de 2026" })).toBeVisible();
    await saveRegion(page, browser, "flat", main, { height: 620 });

    await open(page, "Resumen anual");
    await expect(page.getByText("Mes con más gasto")).toBeVisible();
    await saveRegion(page, browser, "annual", main, { height: 900 });

    await openSettings(page, "Recurrentes");
    await expect(page.getByText("No llegó en diciembre")).toBeVisible();
    await saveRegion(page, browser, "recurring", main, { height: 760 });

    await openSettings(page, "Reglas");
    await expect(page.getByRole("heading", { name: "Reglas guardadas" })).toBeVisible();
    await saveRegion(page, browser, "rules", main, { height: 640 });

    await openSettings(page, "Categorías");
    await expect(page.getByText("Categorías de gasto")).toBeVisible();
    await saveRegion(page, browser, "settings", main, { height: 700 });
  });

  test("a bank nobody knows", async ({ page, browser }) => {
    await page.goto("/");
    await open(page, "Subir extracto");
    await page.getByLabel("Ficheros del banco").setInputFiles({
      name: "banco.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(
        [
          "Banco Ejemplo;Extracto",
          "Fecha Ejemplo;Concepto Ejemplo;Importe Ejemplo;Saldo Ejemplo",
          "16/12/2026;COMPRA LIBRERIA EJEMPLO;-14,67;1003,70",
          "15/12/2026;COMPRA PANADERIA EJEMPLO;-3,20;1018,37",
          "14/12/2026;INGRESO NOMINA EJEMPLO;950,00;1021,57",
        ].join("\n"),
      ),
    });
    await expect(page.getByRole("list", { name: "Vista previa de banco.csv" })).toBeVisible();
    await saveRegion(page, browser, "new-format", page.locator(".screen"), { height: 900 });
  });
});

test.describe("on the iPhone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("with no connection", async ({ page, browser, context }) => {
    await page.goto("/");
    await expect(page.getByText("Gastos del mes", { exact: false }).first()).toBeVisible();
    await page.waitForLoadState("networkidle");
    await context.setOffline(true);
    await expect(page.getByText("Sin conexión").first()).toBeVisible();
    await save(page, browser, "offline-phone", 44);
  });
});

test.describe("moving", () => {
  test.skip(!hasFfmpeg, "the GIFs need ffmpeg");
  test.beforeEach(({ page }) => showPointer(page));

  test.describe("on the iPhone", () => {
    test.use({ viewport: { width: 390, height: 780 } });

    test("confirming with a swipe", async ({ page }) => {
      await page.goto("/");
      await open(page, "Bandeja");
      await page.getByRole("button", { name: "Una a una" }).click();
      const card = page.getByRole("region", { name: "Una a una" });
      await expect(card.getByRole("button", { name: "Cambiar categoría" })).toBeVisible();
      const swipe = async (dx: number) => {
        const box = await card.boundingBox();
        if (!box) throw new Error("no card to swipe");
        const [x, y] = [box.x + box.width / 2 - dx / 2, box.y + 110];
        await page.mouse.move(x, y, { steps: 8 });
        await pause(300);
        await page.mouse.down();
        await page.mouse.move(x + dx, y + 2, { steps: 14 });
        await pause(80);
        await page.mouse.up();
      };
      await record(page, "confirm", { width: 480 }, async () => {
        await pause(900);
        await swipe(220);
        await expect(page.getByText(/^Confirmado METRO/)).toBeVisible();
        await pause(1300);
        await swipe(-220);
        const category = card.getByLabel("Categoría");
        await expect(category).toBeVisible();
        await pause(700);
        await glideTo(page, category);
        await category.selectOption("Ropa");
        await pause(700);
        await press(page, card.getByRole("button", { name: "Guardar y confirmar" }));
        await expect(page.getByText(/^Confirmado PELUQUERIA.* en Ropa/)).toBeVisible();
        await scrollTo(page.getByRole("heading", { level: 1 }), "start");
      });
    });
  });

  test.describe("narrow", () => {
    test.use({ viewport: { width: 720, height: 660 }, deviceScaleFactor: 1 });

    test("splitting a Bizum", async ({ page, request }) => {
      await captureNotice(request, purchase("15/12 22:10", "64,00", "RESTAURANTE EJEMPLO ES"));
      await captureNotice(request, purchase("15/12 23:50", "18,00", "BAR EJEMPLO ES"));
      await captureNotice(
        request,
        "Has recibido un Bizum de 41,00  EUR de Ana López G. por Lo de anoche",
        "2026-12-16T09:30:00",
      );
      await page.goto("/");
      await open(page, "Bandeja");
      const row = page.getByRole("listitem").filter({ hasText: "Lo de anoche" }).last();
      const openForm = row.getByRole("button", { name: "Repartir en partes" });
      await expect(openForm).toBeVisible();
      await row.evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.evaluate(() => scrollBy(0, -90));
      await record(page, "split", { width: 720 }, async () => {
        await pause(1500);
        await press(page, openForm);
        const drinks = row.getByLabel("Parte de BAR EJEMPLO ES").first();
        await expect(drinks).toBeVisible();
        await scrollTo(drinks, "center");
        await pause(1300);
        await press(page, drinks);
        await drinks.fill("");
        await drinks.pressSequentially("12,00", { delay: 130 });
        await pause(300);
        await drinks.blur();
        await expect(row.getByLabel("Parte de RESTAURANTE EJEMPLO ES").first()).toHaveValue(
          /29,00/,
        );
        await pause(1300);
        const done = row.getByRole("button", { name: "Guardar y confirmar" });
        await expect(done).toBeEnabled();
        await press(page, done);
        await expect(done).toHaveCount(0);
        await scrollTo(page.getByRole("heading", { level: 1 }), "start");
      });
    });
  });

  test.describe("the month", () => {
    test.use({ viewport: { width: 720, height: 800 }, deviceScaleFactor: 1 });

    test("squaring it", async ({ page, request }) => {
      await aPurchaseTypedWithAnotherAmount(request);
      await page.goto("/");
      await open(page, "Cuadre");
      await page.getByLabel("Mes").fill("2026-11");
      await page.getByLabel("Mes").blur();
      const account = page.getByRole("region", { name: "Cuenta principal", exact: true });
      await expect(account.getByRole("status")).toHaveText("Sin cuadrar");
      await account.evaluate((element) => element.scrollIntoView({ block: "start" }));
      await page.evaluate(() => scrollBy(0, -60));
      await record(page, "square", { width: 720 }, async () => {
        await pause(1800);
        await press(page, account.getByRole("button", { name: "Juntar" }));
        await expect(account.getByRole("status")).toHaveText("Cuadrado");
        await scrollTo(page.getByRole("heading", { level: 1 }), "start");
      });
    });
  });

  test.describe("wide", () => {
    test.use({ viewport: { width: 1200, height: 620 }, deviceScaleFactor: 1 });

    test("undoing", async ({ page, request }) => {
      // So the list of changes opens on the owner's, not on the names this file gives.
      const { movements } = await (await request.get("/api/inbox")).json();
      for (const { id } of movements.slice(-5))
        expect((await request.post(`/api/movements/${id}/confirm`)).ok()).toBe(true);
      await page.goto("/");
      await open(page, "Bandeja");
      const changes = page.locator("details.changes");
      await changes.locator("summary").click();
      const first = page.getByRole("button", { name: "Confirmar" }).first();
      await expect(first).toBeVisible();
      await record(page, "undo", { width: 760, region: page.locator(".screen") }, async () => {
        await pause(900);
        await press(page, first);
        await expect(page.getByText("2 por revisar")).toBeVisible();
        await pause(1400);
        await press(page, changes.getByRole("button", { name: /^Deshacer/ }).first());
        await expect(page.getByText("3 por revisar")).toBeVisible();
      });
    });
  });
});

/** In place of the movement of a dinner of November, one entered by hand with the tip left out. */
async function aPurchaseTypedWithAnotherAmount(request: APIRequestContext) {
  const found = await request.get("/api/movements", {
    params: { month: "2026-11", account: "Cuenta principal", text: "RESTAURANTE" },
  });
  let typed = false;
  for (const { id, date, amount_cents } of await found.json()) {
    const { statement_line } = await (await request.get(`/api/movements/${id}`)).json();
    if (!statement_line) continue;
    expect((await request.delete(`/api/movements/${id}`)).ok()).toBe(true);
    const entered = await request.post("/api/movements", {
      data: {
        account: "Cuenta principal",
        amount_cents: amount_cents + 200,
        date,
        memo: "Cena con amigos",
        category: "Ocio",
      },
    });
    expect(entered.ok()).toBe(true);
    typed = true;
    break;
  }
  expect(typed).toBe(true);
}
