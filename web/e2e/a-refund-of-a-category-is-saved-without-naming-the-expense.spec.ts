import type { APIRequestContext, Page } from "@playwright/test";
import { formatCents } from "../src/format/cents.ts";
import { screenshot } from "./screenshot.ts";
import { captureNotice, openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

// The payment names no expense, and is bigger than all that the demo spends in a month: nothing
// but what a test spends has room for it.
const MEMO = "Lo que te debia";
const PAID = 900000;

/** An expense of November in cash, already confirmed; its id. */
async function spend(request: APIRequestContext, category: string, cents: number, day = "20") {
  const entry = { amount_cents: -cents, date: `2026-11-${day}`, memo: "Compra ejemplo", category };
  const answer = await request.post("/api/movements", { data: { account: "Efectivo", ...entry } });
  return (await answer.json()).id as number;
}

/** The Bizum of 9.000 € that arrives on 28 November; its id. */
const receive = (request: APIRequestContext) =>
  captureNotice(
    request,
    `Has recibido un Bizum de 9.000,00  EUR de Ana López G. por ${MEMO}`,
    "2026-11-28T12:00:00",
  );

/** What each part of the payment is: the category it pays back or counts in, and its expense. */
async function partsOf(request: APIRequestContext, payment: number) {
  const { splits } = await (await request.get(`/api/movements/${payment}`)).json();
  return splits.map(
    (split: {
      kind: string;
      category: string | null;
      refund_of: number | null;
      amount_cents: number;
    }) => [split.kind, split.category ?? split.refund_of, split.amount_cents],
  );
}

const said = (page: Page, text: string | RegExp) =>
  page.getByRole("status").filter({ hasText: text });

const waiting = (page: Page) =>
  page.getByRole("list", { name: "Por revisar" }).getByRole("listitem").filter({ hasText: MEMO });

async function openDetail(page: Page) {
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Movimientos" })
    .click();
  const filters = page.getByRole("form", { name: "Filtros" });
  await filters.getByLabel("Mes").fill("2026-11");
  await filters.getByLabel("Texto").fill(MEMO);
  const row = page.getByRole("list", { name: "Movimientos" }).getByRole("listitem");
  await expect(row).toHaveCount(1);
  await row.getByRole("button", { name: "Ver detalle" }).click();
  return { row, detail: page.getByRole("region", { name: "Detalle" }) };
}

test("money in is saved as the refund of a category from the inbox, never of more than it has spent", async ({
  page,
  request,
}, testInfo) => {
  const payment = await receive(request);
  await openInbox(page);
  const row = waiting(page);
  await expect(row).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-money-in"), fullPage: true });
  await row.getByRole("button", { name: "Reembolsa una categoría" }).click();
  const form = row.getByRole("form", { name: "Reembolsa una categoría" });
  const category = form.getByLabel("Categoría");
  // Only what is spent can be paid back.
  await expect(category.getByRole("option", { name: "Alimentación" })).toHaveCount(1);
  await expect(category.getByRole("option", { name: "Nómina" })).toHaveCount(0);
  await category.selectOption("Ocio");
  await form.getByRole("button", { name: "Guardar y confirmar" }).click();

  // More than Ocio spent that month: it says what is left, and the form stays as it was.
  await expect(said(page, /^En Ocio quedan .* gastados en noviembre de 2026/)).toBeVisible();
  await expect(category).toHaveValue("Ocio");
  await page.screenshot({
    path: screenshot(testInfo, "inbox-refund-category-refused"),
    fullPage: true,
  });

  await spend(request, "Ocio", PAID);
  await form.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(said(page, "en Reembolso de Ocio.")).toBeVisible();
  await expect(row).toHaveCount(0);
  expect(await partsOf(request, payment)).toEqual([["refund", "Ocio", PAID]]);

  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(row).toBeVisible();
});

test("what the ticked expenses leave of a payment pays back a category", async ({
  page,
  request,
}, testInfo) => {
  const dinner = await spend(request, "Transporte", 300000, "27");
  await spend(request, "Ocio", 600000);
  const payment = await receive(request);
  await openInbox(page);
  const row = waiting(page);
  await row.getByRole("button", { name: "Repartir en partes" }).click();
  const form = row.getByRole("form", { name: "Repartir en partes" });
  const part = form.getByLabel("Parte de Compra ejemplo").first();
  await part.fill("3000,00");
  await part.blur();
  await expect(form).toContainText(`Otros ingresos${formatCents(600000)}`);

  await form.getByLabel("El resto es").selectOption({ label: "Reembolso de Ocio" });
  await expect(form).toContainText(`Reembolso de Ocio${formatCents(600000)}`);
  await page.screenshot({ path: screenshot(testInfo, "inbox-split-category"), fullPage: true });
  await form.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(said(page, "Confirmado Ana López G.")).toBeVisible();
  expect(await partsOf(request, payment)).toEqual([
    ["refund", dinner, 300000],
    ["refund", "Ocio", 600000],
  ]);
});

test("from its detail, a payment pays back a category, then the expense it turns out to be", async ({
  page,
  request,
}, testInfo) => {
  const travel = await spend(request, "Transporte", PAID);
  const payment = await receive(request);
  await page.goto("/");
  const { row, detail } = await openDetail(page);
  await detail.getByRole("button", { name: "Reembolsa una categoría" }).click();
  const form = detail.getByRole("form", { name: "Reembolsa una categoría" });
  await form.getByLabel("Categoría").selectOption("Transporte");
  await form.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(detail).toContainText(`Reembolso de Transporte ${formatCents(PAID)}`);
  await expect(row).toContainText("Reembolso de Transporte · Confirmado");
  await page.screenshot({ path: screenshot(testInfo, "movement-refund-category"), fullPage: true });

  // The expense it pays back is known now, though all that Transporte spent is already paid back.
  await detail.getByRole("button", { name: "Elegir gasto" }).click();
  await detail.getByLabel("Buscar gasto").fill("compra ejemplo");
  await detail.getByRole("button", { name: /Compra ejemplo/ }).click();
  await expect(detail.getByRole("button", { name: "Es de otro gasto" })).toBeVisible();
  expect(await partsOf(request, payment)).toEqual([["refund", travel, PAID]]);

  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(detail).toContainText(`Reembolso de Transporte ${formatCents(PAID)}`);
});

test("a payment confirmed as a refund of a category is split in its detail", async ({
  page,
  request,
}) => {
  const travel = await spend(request, "Transporte", PAID);
  const payment = await receive(request);
  const choice = { refund_category: "Transporte" };
  expect((await request.put(`/api/movements/${payment}/splits`, { data: choice })).status()).toBe(
    200,
  );
  await page.goto("/");
  const { detail } = await openDetail(page);
  await detail.getByRole("button", { name: "Repartir en partes" }).click();
  const form = detail.getByRole("form", { name: "Repartir en partes" });
  // It opens on what it is.
  await expect(form).toContainText(`Reembolso de Transporte${formatCents(PAID)}`);
  const part = form.getByLabel("Parte de Compra ejemplo");
  await part.fill("4000,00");
  await part.blur();
  await expect(form).toContainText(`Reembolso de Transporte${formatCents(500000)}`);
  await form.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect
    .poll(() => partsOf(request, payment))
    .toEqual([
      ["refund", travel, 400000],
      ["refund", "Transporte", 500000],
    ]);
});
