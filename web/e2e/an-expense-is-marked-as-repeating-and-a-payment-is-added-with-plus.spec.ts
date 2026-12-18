import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox } from "./service.ts";

// The day of the month in Madrid, as the Recurring screen says it: "Llegó el 7".
const todayNumber = Number(
  new Intl.DateTimeFormat("en-GB", { day: "numeric", timeZone: "Europe/Madrid" }).format(
    new Date(),
  ),
);

test("an expense marked «Se repite» and a payment added with + are both on the Recurring screen", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: each size has texts of its own.
  const size = testInfo.project.name.toUpperCase();
  // The service cleans EJEMPLO (a city, to it) off the rule's text, so the text has none.
  const charge = `REPITE ${size}`;
  const added = `ALTA ${size} EJEMPLO`;
  await capturePurchase(request, `${charge} ES`, "11,37");

  await openInbox(page);
  const expense = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: charge });
  await expense.getByRole("button", { name: "Se repite" }).click();
  await expense.getByLabel("Frecuencia").selectOption("Cada mes");
  await page.screenshot({ path: screenshot(testInfo, "inbox-repeats"), fullPage: true });
  await expense.getByRole("button", { name: "Guardar" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Marcado el pago recurrente «Todo gasto en ${charge}` }),
  ).toBeVisible();

  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Recurrentes" })
    .click();
  const payments = page.getByRole("list", { name: "Pagos recurrentes" }).getByRole("listitem");
  await expect(payments.filter({ hasText: charge })).toContainText(`Llegó el ${todayNumber}`);

  await page.getByRole("button", { name: "Añadir pago recurrente" }).click();
  const form = page.getByRole("form", { name: "Nuevo pago recurrente" });
  await form.getByLabel("Texto del cargo").fill(added);
  await form.getByLabel("Nombre a mostrar").fill(`Alta ${size}`);
  await form.getByLabel("Importe").fill("9,99");
  await form.getByLabel("Día").fill("28");
  await page.screenshot({ path: screenshot(testInfo, "recurring-adding"), fullPage: true });
  await form.getByRole("button", { name: "Añadir pago" }).click();

  await expect(payments.filter({ hasText: `Alta ${size}` })).toContainText("Esperado");
  await expect(page.getByRole("heading", { level: 2, name: "Cada año" })).toBeVisible();

  // Its charge comes with another amount: the row says what it was before.
  await capturePurchase(request, `${added} ES`, "14,65");
  await page.reload();
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Recurrentes" })
    .click();
  await expect(payments.filter({ hasText: `Alta ${size}` })).toContainText(
    `Llegó el ${todayNumber}`,
  );
  await expect(payments.filter({ hasText: `Alta ${size}` })).toContainText("antes 9,99");
  await page.screenshot({ path: screenshot(testInfo, "recurring-screen"), fullPage: true });
});
