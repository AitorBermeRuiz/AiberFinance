import { expect, test } from "@playwright/test";
import { capturePurchase, hold } from "./service.ts";

test("an amount the service refuses stays typed in its open form, before and after the answer", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: this one buys at a merchant of its own, for
  // less than any other spec's payment, which then cannot land on it.
  const merchant = `FORMULARIO ABIERTO ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "6,00");
  await page.goto("/");
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  await row.getByRole("button", { name: "Por cobrar" }).click();
  const marks = await hold(page, "**/api/movements/*/expected-refund");
  const amount = row.getByLabel("Otro importe");

  await amount.fill("99,00");
  await row.getByRole("button", { name: "Guardar" }).click();

  // On its way: the form has not closed on the hope that the service will accept.
  await expect.poll(() => marks.asked).toBe(1);
  await expect(amount).toHaveValue("99,00");

  marks.release();

  await expect(
    page.getByRole("status").filter({ hasText: "No puedes esperar más de lo que costó: 6,00 €." }),
  ).toBeVisible();
  await expect(amount).toHaveValue("99,00");
});
