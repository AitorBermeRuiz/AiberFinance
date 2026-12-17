import { expect, test } from "@playwright/test";
import { formatCents } from "../src/format/cents.ts";
import { screenshot } from "./screenshot.ts";
import { captureNotice, capturePurchase, hold, openInbox, todayAt } from "./service.ts";

// Every spec and screen size shares one store and may run at once, and a payment is proposed as
// the refund of the latest expense of the 30 days it fits in. Each size's Bizum is bigger than
// any other spec's purchase, and the Mac's is bigger than the iPhone's whole dinner, bought a
// minute later: each is proposed as the refund of its own dinner. Each Bizum arrives the minute
// of its purchases, which no other spec uses: its dinner is the last expense before it, so it is
// not split among consecutive expenses. The latest purchases of the day are another spec's, so
// no other payment lands on these.
const SIZES = {
  iphone: {
    time: "00:03",
    dinner: "2736,00",
    drinks: "684,00",
    paid: "2280,00",
    paidCents: 228000,
    // What the service splits in proportion to what each has left, then once the drinks are typed.
    proposed: { dinner: 182400, drinks: 45600 },
    // Typed over what the drinks have left: their part stays at it and the excess is income.
    over: "700,00",
    capped: { drinks: 68400, income: 1600 },
    typed: "510,00",
    parts: { dinner: 177000, drinks: 51000 },
  },
  mac: {
    time: "00:02",
    dinner: "3420,00",
    drinks: "855,00",
    paid: "2850,00",
    paidCents: 285000,
    proposed: { dinner: 228000, drinks: 57000 },
    over: "900,00",
    capped: { drinks: 85500, income: 4500 },
    typed: "610,00",
    parts: { dinner: 224000, drinks: 61000 },
  },
};

test("a Bizum is split between a dinner and the drinks as the service computes, and confirmed", async ({
  page,
  request,
}, testInfo) => {
  const size = SIZES[testInfo.project.name as keyof typeof SIZES];
  const name = testInfo.project.name.toUpperCase();
  const dinner = `RESTAURANTE EJEMPLO ${name} ES`;
  const drinks = `BAR EJEMPLO ${name} ES`;
  const memo = `Cena y copas ${testInfo.project.name}`;
  const drinksId = await capturePurchase(request, drinks, size.drinks, size.time);
  const dinnerId = await capturePurchase(request, dinner, size.dinner, size.time);
  const bizumId = await captureNotice(
    request,
    `Has recibido un Bizum de ${size.paid}  EUR de Ana López G. por ${memo}`,
    todayAt(size.time),
  );
  const paid = formatCents(size.paidCents);

  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: memo });
  await row.getByRole("button", { name: "Repartir en partes" }).click();

  // It opens with the proposal: the whole Bizum pays back the dinner.
  const form = row.getByRole("form", { name: "Repartir en partes" });
  const dinnerPart = form.getByLabel(`Parte de ${dinner}`);
  const drinksPart = form.getByLabel(`Parte de ${drinks}`);
  await expect(form).toContainText(`Ana López G. · +${paid}`);
  await expect(form.getByRole("checkbox", { name: dinner })).toBeChecked();
  await expect(form.getByRole("checkbox", { name: drinks })).not.toBeChecked();
  await expect(dinnerPart).toHaveValue(paid);

  // Ticking the drinks splits it in proportion to what each has left.
  await form.getByRole("checkbox", { name: drinks }).check();
  await expect(dinnerPart).toHaveValue(formatCents(size.proposed.dinner));
  await expect(drinksPart).toHaveValue(formatCents(size.proposed.drinks));
  await expect(form).toContainText(`Repartido ${paid} de ${paid}`);
  await page.screenshot({ path: screenshot(testInfo, "inbox-split-opened"), fullPage: true });

  // Typed up to what the drinks have left, then over it: the field shows the part the service
  // keeps, and the excess shows as income.
  await drinksPart.fill(size.drinks);
  await drinksPart.blur();
  await expect(drinksPart).toHaveValue(formatCents(size.capped.drinks));
  await drinksPart.fill(size.over);
  await drinksPart.blur();
  await expect(form).toContainText(`Otros ingresos${formatCents(size.capped.income)}`);
  await expect(drinksPart).toHaveValue(formatCents(size.capped.drinks));
  // The same amount again changes nothing the service computes, and the field still says so.
  await drinksPart.fill(size.over);
  await drinksPart.blur();
  await expect(drinksPart).toHaveValue(formatCents(size.capped.drinks));

  // An amount typed by hand for the drinks leaves the dinner the rest. What is being typed in the
  // dinner while that is on its way stays there, and is taken when the dinner's field is left.
  const splits = await hold(page, "**/api/movements/*/refund-candidates*");
  await drinksPart.fill(size.typed);
  await drinksPart.blur();
  await expect.poll(() => splits.asked).toBe(1);
  await dinnerPart.fill("1");
  splits.release();
  await expect(drinksPart).toHaveValue(formatCents(size.parts.drinks));
  await expect(dinnerPart).toHaveValue("1");
  await expect(dinnerPart).toBeFocused();
  await dinnerPart.fill(formatCents(size.parts.dinner));
  await dinnerPart.blur();
  await expect(dinnerPart).toHaveValue(formatCents(size.parts.dinner));
  await expect(drinksPart).toHaveValue(formatCents(size.parts.drinks));
  await expect(form).toContainText(`Repartido ${paid} de ${paid}`);
  await page.screenshot({ path: screenshot(testInfo, "inbox-split-typed"), fullPage: true });

  await form.getByRole("button", { name: "Guardar y confirmar" }).click();

  await expect(page.getByRole("button", { name: "Deshacer el último cambio" })).toBeVisible();
  const movement = await (await request.get(`/api/movements/${bizumId}`)).json();
  expect(movement.status).toBe("confirmed");
  expect(movement.splits).toHaveLength(2);
  expect(movement.splits).toEqual(
    expect.arrayContaining([
      expect.objectContaining({
        kind: "refund",
        refund_of: dinnerId,
        amount_cents: size.parts.dinner,
      }),
      expect.objectContaining({
        kind: "refund",
        refund_of: drinksId,
        amount_cents: size.parts.drinks,
      }),
    ]),
  );
});
