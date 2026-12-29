import { screenshot } from "./screenshot.ts";
import { captureNotice, capturePurchase, openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

test("a payment nothing links to an expense waits first in the inbox until the owner chooses one", async ({
  page,
  request,
}, testInfo) => {
  const petrol = "GASOLINERA LEJANA ES";
  const petrolId = await capturePurchase(request, petrol, "52,61");
  const paymentId = await captureNotice(
    request,
    "Has recibido un Bizum de 18,35  EUR de Ana López G. por luz",
  );
  const read = async (id: number) => (await request.get(`/api/movements/${id}`)).json();

  await openInbox(page);
  const row = page.getByRole("list", { name: "Por revisar" }).getByRole("listitem").first();
  await expect(row).toContainText("Ana López G.");
  await expect(row).toContainText(
    "No sé qué gasto devuelve: mientras no lo elijas, cuenta en Otros ingresos.",
  );
  // The purchase of that same day keeps its figure.
  expect(await read(petrolId)).toMatchObject({ refunded_cents: 0, remaining_cents: 5261 });
  await page.screenshot({ path: screenshot(testInfo, "inbox-no-expense"), fullPage: true });

  await row.getByRole("button", { name: "Elegir gasto" }).click();
  const expenses = row.getByRole("form", { name: "Elegir gasto" });
  await expect(expenses.getByRole("button", { name: petrol })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-choose-expense"), fullPage: true });
  await expenses.getByRole("button", { name: petrol }).click();

  await expect(page.getByRole("button", { name: "Deshacer el último cambio" })).toBeVisible();
  expect(await read(paymentId)).toMatchObject({
    status: "confirmed",
    splits: [{ kind: "refund", refund_of: petrolId, amount_cents: 1835 }],
  });
});

test("in the one by one view, swiping it left opens the list of expenses", async ({
  page,
  request,
}) => {
  await captureNotice(request, "Has recibido un Bizum de 18,35  EUR de Ana López G. por luz");
  await openInbox(page);
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  const left = card.getByText(/Quedan \d+/);
  // The payment arrived last, so it is the last one.
  for (let n = Number((await left.innerText()).match(/\d+/)?.[0]); n > 1; n--) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }
  await expect(card).toContainText("No sé qué gasto devuelve");

  await card.locator(".amount").first().scrollIntoViewIfNeeded();
  const amount = await card.locator(".amount").first().boundingBox();
  if (!amount) throw new Error("the card shows no amount");
  await page.mouse.move(amount.x + 200, amount.y + 10);
  await page.mouse.down();
  await page.mouse.move(amount.x + 20, amount.y + 10, { steps: 4 });
  await page.mouse.up();

  await expect(card.getByRole("form", { name: "Elegir gasto" })).toBeVisible();
});
