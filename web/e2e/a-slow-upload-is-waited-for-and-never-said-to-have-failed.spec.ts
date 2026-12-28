import type { APIRequestContext, Page } from "@playwright/test";
import { captureNotice, hold, openbankAccountFile, statementDay, todayAt } from "./service.ts";
import { expect, test } from "./test.ts";

const minute = 60_000;
// Today in Madrid, as the text of a card purchase's line writes it.
const isoDay = statementDay.split("/").reverse().join("-");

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

const choose = (page: Page, name: string, text: string, amount: string, day = isoDay) =>
  page.getByLabel("Ficheros del banco").setInputFiles({
    name,
    mimeType: "application/vnd.ms-excel",
    buffer: openbankAccountFile([
      `COMPRA EN ${text}, CON LA TARJETA : 0000000000000000 EL ${day}`,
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
    "Subiendo. Cuando termine, verás el resumen.",
  );
  await expect(page.getByLabel("Ficheros del banco")).toBeDisabled();
  upload.release();
  await expect(uploadedNow(page)).toContainText(
    "Subido lento.xls a Openbank: 1 línea leída, 0 juntadas y 1 movimiento nuevo.",
  );
  await expect(uploadedSoFar(page)).toContainText("lento.xls");
  await expect(page.getByText("Subiendo")).toHaveCount(0);
});

test("an upload that ends on another screen shows there what it brought, and keeps its summary", async ({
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

  await open(page, "Bandeja");
  const list = page.getByRole("list", { name: "Por revisar" });
  await expect(list).toBeVisible();
  await expect(list).not.toContainText("TIENDA APARTE");

  upload.release();
  // The screen left open shows what the upload brought, and the summary waits for the owner.
  await expect(list).toContainText("TIENDA APARTE");
  const toSee = page.getByText("Mira en «Subir extracto» cómo ha quedado.");
  await expect(toSee).toBeVisible();
  await open(page, "Subir extracto");
  await expect(uploadedNow(page)).toContainText("Subido aparte.xls a Openbank: 1 línea leída");
  await expect(uploadedSoFar(page)).toContainText("aparte.xls");

  // Once seen and left, it does not come back.
  await open(page, "Bandeja");
  await expect(list).toBeVisible();
  await expect(toSee).toHaveCount(0);
  await open(page, "Subir extracto");
  await expect(uploadedSoFar(page)).toBeVisible();
  await expect(uploadedNow(page)).toHaveCount(0);
});

test("the card under review stays, with what is typed in it, when an upload brings an older one", async ({
  page,
}) => {
  await page.goto("/");
  await open(page, "Subir extracto");
  const upload = await hold(page, "**/api/statements", "POST");
  await choose(page, "anterior.xls", "TIENDA ANTERIOR", "-8,61", "2026-12-01");
  await expect.poll(() => upload.asked).toBe(1);
  await open(page, "Bandeja");
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  const left = card.getByText(/Quedan \d+/);
  const before = Number((await left.innerText()).match(/\d+/)?.[0]);
  const merchant = await card.locator(".merchant").first().innerText();
  await card.getByRole("button", { name: "Cambiar categoría" }).click();
  await card.getByLabel("Categoría").selectOption("Ocio");

  upload.release();

  await expect(left).toContainText(`Quedan ${before + 1}.`);
  await expect(card.locator(".merchant").first()).toHaveText(merchant);
  await expect(card.getByLabel("Categoría")).toHaveValue("Ocio");
});

test("a notice that arrives during an upload shows when moving to the Bandeja", async ({
  page,
  request,
}) => {
  await page.goto("/");
  await open(page, "Subir extracto");
  const upload = await hold(page, "**/api/statements", "POST");
  await choose(page, "bar.xls", "BAR LEJANO", "-8,67", "2026-12-15");
  await expect.poll(() => upload.asked).toBe(1);
  await captureNotice(
    request,
    "Has recibido un Bizum de 4,30  EUR de Ana López G. por copas lejano",
    todayAt("12:00"),
  );

  await open(page, "Bandeja");

  await expect(page.getByRole("main")).toContainText("copas lejano");
  upload.release();
});

/** Shows in «Una a una» a payment whose proposal an upload changes once it ends: its card, and how
 * to end the upload. */
async function openPayment(page: Page, request: APIRequestContext) {
  await captureNotice(
    request,
    "Has recibido un Bizum de 4,30  EUR de Ana López G. por copas lejano cine",
    todayAt("12:00"),
  );
  await page.goto("/");
  await open(page, "Subir extracto");
  const upload = await hold(page, "**/api/statements", "POST");
  await choose(page, "bar.xls", "BAR LEJANO", "-8,67", "2026-12-15");
  await expect.poll(() => upload.asked).toBe(1);
  await open(page, "Bandeja");
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  const left = card.getByText(/Quedan \d+/);
  const count = Number((await left.innerText()).match(/\d+/)?.[0]);
  // The payment arrived last, so it is the last one.
  for (let skipped = 1; skipped < count; skipped++) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }
  await expect(card).toContainText("copas lejano");
  const endUpload = async () => {
    upload.release();
    await expect(left).toContainText("Quedan 2.");
    await expect(card).toContainText("copas lejano");
  };
  return { card, endUpload };
}

/** Opens its split form: the row of the expense proposed first and the checkbox of the one the
 * upload brings. */
async function openSplitForm(page: Page, request: APIRequestContext) {
  const { card, endUpload } = await openPayment(page, request);
  await card.getByRole("button", { name: "Repartir en partes" }).click();
  const form = card.getByRole("form", { name: "Repartir en partes" });
  const newer = form.getByRole("checkbox", { name: /BAR LEJANO/ });
  const proposed = form
    .getByRole("listitem")
    .filter({ has: page.getByRole("checkbox", { checked: true }) });
  // Several expenses share its merchant: only its date tells it apart.
  const day = await proposed.locator(".muted").innerText();
  await expect(newer).toHaveCount(0);
  const older = form.getByRole("listitem").filter({ hasText: day });
  return { older, newer, endUpload };
}

test("a split form open in a payment takes the new proposal when an upload changes it", async ({
  page,
  request,
}) => {
  const { older, newer, endUpload } = await openSplitForm(page, request);
  // In an amount, with nothing typed.
  const amount = older.getByRole("textbox");
  await amount.focus();

  await endUpload();
  await expect(newer).toBeChecked();
  await page.keyboard.press("Tab");

  // Saved as it is, it records the new proposal: the amount left is not taken as typed.
  await expect(newer).toBeChecked();
  await expect(older.getByRole("checkbox", { checked: true })).toHaveCount(0);
});

test("a category form keeps the category it shows when an upload changes the proposal", async ({
  page,
  request,
}) => {
  const { categories } = await (await request.get("/api/categories")).json();
  const income = categories.find((one: { kind: string }) => one.kind === "income").name;
  // Proposed as that income until the upload ends, and then as a refund.
  let ended = false;
  await page.route("**/api/inbox", async (route) => {
    const response = await route.fetch();
    const inbox = await response.json();
    const payment = inbox.movements.find(
      (one: { memo: string }) => one.memo === "copas lejano cine",
    );
    if (!ended) {
      payment.splits = [
        { ...payment.splits[0], kind: "income", category: income, refund_of: null },
      ];
    }
    await route.fulfill({ response, json: inbox });
  });
  const { card, endUpload } = await openPayment(page, request);
  await card.getByRole("button", { name: "Es un ingreso" }).click();
  const category = card.getByLabel("Categoría");
  await expect(category).toHaveValue(income);
  await card.getByLabel("Nota").fill("cena de Ana");

  ended = true;
  await endUpload();

  await expect(card.locator(".proposal")).toContainText("Reembolso");
  await expect(category).toHaveValue(income);
  await expect(card.getByLabel("Nota")).toHaveValue("cena de Ana");
  // A read still on its way would fail the test as it ends.
  await page.unrouteAll({ behavior: "wait" });
});

test("an amount being typed when an upload changes the proposal goes with the expenses it was typed for", async ({
  page,
  request,
}) => {
  const { older, newer, endUpload } = await openSplitForm(page, request);
  const amount = older.getByRole("textbox");
  await amount.fill("1");

  await endUpload();
  await expect(amount).toHaveValue("1");
  await amount.blur();

  await expect(amount).toHaveValue(/^1,00/);
  await expect(older.getByRole("checkbox")).toBeChecked();
  await expect(newer).not.toBeChecked();
});

test("an approval that ends unknown while on another screen says so on the way back, with the account chosen", async ({
  page,
}) => {
  await page.goto("/");
  await open(page, "Subir extracto");
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "otro.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Banco Lento;Extracto\nFecha L;Concepto L;Importe L;Saldo L\n" +
        `${statementDay};COMPRA TIENDA LEJANA;-8,53;903,70`,
    ),
  });
  let cut = () => {};
  const isCut = new Promise<void>((resolve) => {
    cut = resolve;
  });
  await page.route("**/api/statements/previews/*/accept", async (route) => {
    await isCut;
    await route.fulfill({ status: 500, body: "Internal Server Error" });
  });
  await page.getByRole("radio", { name: "Usar una cuenta que ya existe" }).check();
  await page.getByRole("combobox").selectOption("Openbank");
  await page.getByRole("button", { name: "Aprobar y subir" }).click();
  await expect(page.getByText("Subiendo extractos")).toBeVisible();
  await page.getByRole("combobox").selectOption("CaixaBank");
  await open(page, "Bandeja");
  await expect(page.getByText("Subiendo extractos")).toBeVisible();
  cut();
  await expect(page.getByText("Subiendo extractos")).toHaveCount(0);

  const accounts = await hold(page, "**/api/accounts");
  await open(page, "Subir extracto");
  const said = uploadedNow(page).getByText("No se sabe si la subida ha terminado");
  await expect(said).toBeVisible();
  // Until the accounts are read, the one chosen is not on screen: nothing goes to it.
  const approve = page.getByRole("button", { name: "Aprobar y subir" });
  await expect(approve).toBeDisabled();
  accounts.release();
  await expect(approve).toBeEnabled();
  // A retry goes to the account chosen last, not to the one suggested.
  await expect(page.getByRole("combobox")).toHaveValue("CaixaBank");

  // Asked for again while it is open, the screen reads the list and keeps the preview.
  const readAgain = page.waitForRequest("**/api/statements");
  await open(page, "Subir extracto");
  await readAgain;
  await expect(said).toBeVisible();
});

test("a format cannot go to an account that could not be read, and the screen says why and tries again", async ({
  page,
}) => {
  await page.goto("/");
  await page.route("**/api/accounts", (route) => route.fulfill({ status: 500, body: "" }));
  await open(page, "Subir extracto");
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "otro.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(
      "Banco Mudo;Extracto\nFecha M;Concepto M;Importe M;Saldo M\n" +
        `${statementDay};COMPRA TIENDA MUDA;-8,53;903,70`,
    ),
  });

  await page.getByRole("radio", { name: "Usar una cuenta que ya existe" }).check();

  const why = page.getByText("No se han podido leer las cuentas.");
  await expect(why).toBeVisible();
  await expect(page.getByRole("button", { name: "Aprobar y subir" })).toBeDisabled();

  await page.unroute("**/api/accounts");
  await page.getByRole("button", { name: "Reintentar" }).click();
  await page.getByRole("combobox").selectOption("CaixaBank");
  await expect(why).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Aprobar y subir" })).toBeEnabled();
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
