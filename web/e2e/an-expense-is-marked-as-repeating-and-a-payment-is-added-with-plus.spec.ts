import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox, openSettings } from "./service.ts";
import { expect, NOW, test } from "./test.ts";

// The day of the month in Madrid, as the Recurring screen says it: "Llegó el 7".
const todayNumber = Number(
  new Intl.DateTimeFormat("en-GB", { day: "numeric", timeZone: "Europe/Madrid" }).format(NOW),
);

test("an expense marked «Se repite» and a payment added with + are both on the Recurring screen", async ({
  page,
  request,
}, testInfo) => {
  // The service cleans EJEMPLO (a city, to it) off the rule's text, so the text has none.
  const charge = "CUOTA REPITE";
  const added = "ALTA EJEMPLO";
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

  await openSettings(page, "Recurrentes");
  const payments = page.getByRole("list", { name: "Pagos recurrentes" }).getByRole("listitem");
  await expect(payments.filter({ hasText: charge })).toContainText(`Llegó el ${todayNumber}`);

  await page.getByRole("button", { name: "Añadir pago recurrente" }).click();
  const form = page.getByRole("form", { name: "Nuevo pago recurrente" });
  await form.getByLabel("Texto del cargo").fill(added);
  await form.getByLabel("Nombre a mostrar").fill("Alta del gimnasio");
  await form.getByLabel("Importe").fill("9,99");
  await form.getByLabel("Día").fill("28");
  await page.screenshot({ path: screenshot(testInfo, "recurring-adding"), fullPage: true });
  await form.getByRole("button", { name: "Añadir pago" }).click();

  await expect(payments.filter({ hasText: "Alta del gimnasio" })).toContainText("Esperado");
  await expect(page.getByRole("heading", { level: 2, name: "Cada año" })).toBeVisible();

  // Its charge comes with another amount: the row says what it was before.
  await capturePurchase(request, `${added} ES`, "14,65");
  await page.reload();
  await openSettings(page, "Recurrentes");
  await expect(payments.filter({ hasText: "Alta del gimnasio" })).toContainText(
    `Llegó el ${todayNumber}`,
  );
  await expect(payments.filter({ hasText: "Alta del gimnasio" })).toContainText("antes 9,99");
  await page.screenshot({ path: screenshot(testInfo, "recurring-screen"), fullPage: true });
});
