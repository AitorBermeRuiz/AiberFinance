import { expect, test } from "@playwright/test";
import { capturePurchase, hold, openInbox, today } from "./service.ts";

// Every spec and screen size shares one store: each size here uses a merchant and a memo of its
// own, for less than any other spec's payment, which then cannot land on them.

test("a second tap on Confirmar while the first is on its way sends nothing", async ({
  page,
  request,
}, testInfo) => {
  const merchant = `DOBLE TOQUE ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "5,10");
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  const confirms = await hold(page, "**/api/movements/*/confirm");

  await row.getByRole("button", { name: "Confirmar" }).evaluate((button: HTMLButtonElement) => {
    button.click();
    button.click();
  });
  confirms.release();

  // A second confirm would be refused, and its refusal would replace this summary.
  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${merchant} 5,10 € del ${today}` }),
  ).toBeVisible();
  expect(confirms.asked).toBe(1);
});

test("a second tap on Confirmar before the inbox is read again sends nothing", async ({
  page,
  request,
}, testInfo) => {
  const merchant = `TOQUE TARDIO ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "5,13");
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  await expect(row).toBeVisible();
  const confirms = await hold(page, "**/api/movements/*/confirm");
  confirms.release();
  const inbox = await hold(page, "**/api/inbox");
  const summary = page
    .getByRole("status")
    .filter({ hasText: `Confirmado ${merchant} 5,13 € del ${today}` });

  await row.getByRole("button", { name: "Confirmar" }).click();
  await expect(summary).toBeVisible();
  // Confirmed, the row is still on screen: the inbox has not been read again.
  await row
    .getByRole("button", { name: "Confirmar" })
    .evaluate((button: HTMLButtonElement) => button.click());
  inbox.release();

  await expect(row).toHaveCount(0);
  await expect(summary).toBeVisible();
  expect(confirms.asked).toBe(1);
});

test("a hand entry submitted twice while the first is on its way is entered once", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
  await page.getByLabel("Importe").fill("5,30");
  await page.getByLabel("Concepto").fill(`Doble ${testInfo.project.name}`);
  await page.getByLabel("Categoría").selectOption("Otros");
  const entries = await hold(page, "**/api/movements");

  // Submitted as Enter does, which no disabled button stops.
  await page.locator("form").evaluate((form: HTMLFormElement) => {
    form.requestSubmit();
    form.requestSubmit();
  });
  entries.release();

  await expect(
    page.getByRole("status").filter({ hasText: /Apuntado en Efectivo: -5,30\s€/ }),
  ).toBeVisible();
  expect(entries.asked).toBe(1);
});
