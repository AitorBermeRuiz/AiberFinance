import type { APIRequestContext, Page } from "@playwright/test";
import { formatCents } from "../src/format/cents.ts";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

// The payment arrives a minute after the dinner, the last expense before it, and is bigger than
// any demo purchase: so it is proposed as the dinner's refund and fits in no other but these.
const DINNER = "ASADOR INVENTADO ES";
const MEMO = "Mi parte del asador";
const PAID = "600,00 €";

/** A card purchase of 19 November; its id. */
const buy = (request: APIRequestContext, merchant: string, time: string, paid: string) =>
  captureNotice(
    request,
    `Openbank info: pago con tu tarjeta **0000 el 19/11 ${time} por ${paid} EUR en ${merchant}.`,
    `2026-11-19T${time}:00`,
  );

/** The dinner of 19 November and the Bizum of the minute after, proposed as its refund. */
async function captureRefund(request: APIRequestContext) {
  const dinner = await buy(request, DINNER, "23:58", "1500,00");
  const payment = await captureNotice(
    request,
    `Has recibido un Bizum de 600,00  EUR de Ana López G. por ${MEMO}`,
    "2026-11-19T23:59:00",
  );
  expect(await paysBack(request, payment)).toEqual([dinner]);
  return { dinner, payment };
}

/** An expense in cash, already confirmed; its id. */
async function spend(request: APIRequestContext, memo: string, date: string, cents: number) {
  const entry = { account: "Efectivo", amount_cents: -cents, date, memo, category: "Ocio" };
  return (await (await request.post("/api/movements", { data: entry })).json()).id as number;
}

/** The expenses the payment pays back; null for a part that is income. */
async function paysBack(request: APIRequestContext, payment: number) {
  const { splits } = await (await request.get(`/api/movements/${payment}`)).json();
  return splits.map((split: { refund_of: number | null }) => split.refund_of);
}

const said = (page: Page, text: string) => page.getByRole("status").filter({ hasText: text });

test("a refund is moved from the inbox to another expense by choosing it, and the move is undone", async ({
  page,
  request,
}, testInfo) => {
  await spend(request, "Teatro ejemplo", "2026-10-25", 90000);
  const museum = await buy(request, "MUSEO INVENTADO ES", "23:57", "900,00");
  const { dinner, payment } = await captureRefund(request);

  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: MEMO });
  await row.getByRole("button", { name: "Es de otro gasto" }).click();

  // The expense it is proposed for goes first and cannot be chosen again; the nearest comes next.
  const form = row.getByRole("form", { name: "Es de otro gasto" });
  const expenses = form.getByRole("list", { name: "Gastos" }).getByRole("button");
  await expect(expenses.nth(0)).toContainText(DINNER);
  await expect(expenses.nth(0)).toBeDisabled();
  await expect(expenses.nth(1)).toContainText("MUSEO INVENTADO ES");
  await expect(expenses.nth(1)).toContainText("19 nov");
  await expect(expenses.nth(1)).toContainText("quedan 900,00 €");
  await expect(expenses.filter({ hasText: "Teatro ejemplo" })).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "inbox-other-expense"), fullPage: true });

  // The rest of the 30 days wait behind a button.
  await form.getByRole("button", { name: /^Ver \d+ más$/ }).click();
  await expect(expenses.filter({ hasText: "Teatro ejemplo" })).toBeVisible();

  await expenses.filter({ hasText: "MUSEO INVENTADO ES" }).click();
  await expect(said(page, `Confirmado Ana López G. ${PAID} del 19/11 en Reembolso.`)).toBeVisible();
  await expect(row).toHaveCount(0);
  expect(await paysBack(request, payment)).toEqual([museum]);

  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(row).toBeVisible();
  expect(await paysBack(request, payment)).toEqual([dinner]);
});

test("one by one, a refund swiped left is moved to an expense found by searching, older or later", async ({
  page,
  request,
}, testInfo) => {
  const older = await spend(request, "Concierto ejemplo", "2025-08-14", 90000);
  const later = await spend(request, "Concierto ejemplo", "2026-12-03", 90000);
  const { payment } = await captureRefund(request);
  await openInbox(page);
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  // The dinner is the oldest of all that waits, then its payment.
  await expect(card).toContainText(DINNER);
  await card.getByRole("button", { name: "Saltar" }).click();
  await expect(card).toContainText(MEMO);

  await card.evaluate((element) => element.scrollIntoView({ block: "start" }));
  const box = await card.boundingBox();
  if (!box) throw new Error("no card to swipe");
  const x = box.x + box.width / 2;
  await page.mouse.move(x, box.y + 20);
  await page.mouse.down();
  await page.mouse.move(x - 160, box.y + 22, { steps: 6 });
  await page.mouse.up();

  const form = card.getByRole("form", { name: "Es de otro gasto" });
  await form.getByLabel("Buscar otro gasto").fill("concierto");
  const found = form.getByRole("button", { name: /Concierto ejemplo/ });
  await expect(found).toHaveCount(2);
  // The later one is fourteen days away; the older one says its year.
  await expect(found.nth(0)).toContainText("3 dic");
  await expect(found.nth(1)).toContainText("14 ago 2025");
  await page.screenshot({
    path: screenshot(testInfo, "inbox-one-by-one-other-expense"),
    fullPage: true,
  });

  await found.nth(1).click();
  await expect(said(page, `Confirmado Ana López G. ${PAID}`)).toBeVisible();
  expect(await paysBack(request, payment)).toEqual([older]);

  // Undone, its card comes back open on the same list.
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await form.getByLabel("Buscar otro gasto").fill("concierto");
  await expect(found).toHaveCount(2);
  await found.nth(0).click();
  await expect.poll(() => paysBack(request, payment)).toEqual([later]);
});

test("an expense with too little left says so, and opens the split with it ticked", async ({
  page,
  request,
}, testInfo) => {
  const small = await buy(request, "MERIENDA INVENTADA ES", "23:57", "400,00");
  const { payment } = await captureRefund(request);
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: MEMO });
  await row.getByRole("button", { name: "Es de otro gasto" }).click();

  const expense = row.getByRole("button", { name: /MERIENDA INVENTADA ES/ });
  await expect(expense).toContainText("quedan 400,00 €");
  await expect(expense).toContainText("No cabe: repartir en partes");
  await page.screenshot({
    path: screenshot(testInfo, "inbox-other-expense-too-little"),
    fullPage: true,
  });
  await expense.click();

  const split = row.getByRole("form", { name: "Repartir en partes" });
  await expect(split.getByRole("checkbox", { name: "MERIENDA INVENTADA ES" })).toBeChecked();
  await expect(split.getByRole("checkbox", { name: DINNER })).not.toBeChecked();
  await expect(split.getByLabel("Parte de MERIENDA INVENTADA ES")).toHaveValue(formatCents(40000));
  await expect(split).toContainText(`Otros ingresos${formatCents(20000)}`);
  await split.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(said(page, `Confirmado Ana López G. ${PAID}`)).toBeVisible();
  expect(await paysBack(request, payment)).toEqual([small, null]);
});

test("from its detail, a refund is moved while pending and again once confirmed, and undone", async ({
  page,
  request,
}, testInfo) => {
  const museum = await buy(request, "MUSEO INVENTADO ES", "23:57", "900,00");
  const cinema = await buy(request, "CINE INVENTADO ES", "23:56", "900,00");
  const { payment } = await captureRefund(request);
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Movimientos" })
    .click();
  const filters = page.getByRole("form", { name: "Filtros" });
  await filters.getByLabel("Mes").fill("2026-11");
  await filters.getByLabel("Texto").fill(MEMO);
  const rows = page.getByRole("list", { name: "Movimientos" }).getByRole("listitem");
  await expect(rows).toHaveCount(1);
  await rows.first().getByRole("button", { name: "Ver detalle" }).click();
  const detail = page.getByRole("region", { name: "Detalle" });
  const open = detail.getByRole("button", { name: "Es de otro gasto" });
  await expect(detail).toContainText("Pendiente");

  await open.click();
  await detail.getByRole("button", { name: /MUSEO INVENTADO ES/ }).click();
  await expect(said(page, `Confirmado Ana López G. ${PAID}`)).toBeVisible();
  await expect(detail).toContainText("Confirmado");
  expect(await paysBack(request, payment)).toEqual([museum]);

  // Confirmed, it still moves; its expense of now goes first and cannot be chosen.
  await open.click();
  await expect(detail.getByRole("button", { name: /MUSEO INVENTADO ES/ })).toBeDisabled();
  await page.screenshot({ path: screenshot(testInfo, "movement-other-expense"), fullPage: true });
  await detail.getByRole("button", { name: /CINE INVENTADO ES/ }).click();
  await expect.poll(() => paysBack(request, payment)).toEqual([cinema]);
  await expect(detail.getByRole("form", { name: "Es de otro gasto" })).toHaveCount(0);

  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect.poll(() => paysBack(request, payment)).toEqual([museum]);
});

test("a note written on a refund stays when it is moved or split from its detail", async ({
  page,
  request,
}) => {
  await buy(request, "MUSEO INVENTADO ES", "23:57", "900,00");
  await buy(request, "MERIENDA INVENTADA ES", "23:56", "400,00");
  const { dinner, payment } = await captureRefund(request);
  const note = "Me lo debía desde octubre";
  await request.put(`/api/movements/${payment}/splits`, { data: { refund_of: dinner, note } });
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Movimientos" })
    .click();
  const filters = page.getByRole("form", { name: "Filtros" });
  await filters.getByLabel("Mes").fill("2026-11");
  await filters.getByLabel("Texto").fill(MEMO);
  await page.getByRole("button", { name: "Ver detalle" }).click();
  const detail = page.getByRole("region", { name: "Detalle" });
  const open = detail.getByRole("button", { name: "Es de otro gasto" });
  await expect(detail).toContainText(note);

  await open.click();
  await detail.getByRole("button", { name: /MUSEO INVENTADO ES/ }).click();
  await expect(said(page, `Confirmado Ana López G. ${PAID}`)).toBeVisible();
  await expect(detail.getByRole("form", { name: "Es de otro gasto" })).toHaveCount(0);
  await expect(detail).toContainText(note);

  await open.click();
  await detail.getByRole("button", { name: /MERIENDA INVENTADA ES/ }).click();
  await detail.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(detail.getByRole("form", { name: "Repartir en partes" })).toHaveCount(0);
  await expect(detail).toContainText(note);
});
