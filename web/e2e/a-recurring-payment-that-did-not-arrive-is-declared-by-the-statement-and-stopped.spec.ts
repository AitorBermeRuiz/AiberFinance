import { screenshot } from "./screenshot.ts";
import { openbankAccountFile, openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("a payment missing from a statement reads «No llegó» and is stopped with «Ya no lo pago»", async ({
  page,
  request,
}, testInfo) => {
  // A payment due on the 1st is five days late only from the 6th; NOW is the 16th.
  const name = "Cuota";
  const added = await request.post("/api/recurring", {
    data: {
      match_text: "CUOTA EJEMPLO",
      display_name: name,
      amount_cents: 1250,
      frequency: "monthly",
      day: 1,
      category: "Ocio",
      account: "Openbank",
    },
  });
  expect(added.ok()).toBe(true);

  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Subir extracto" })
    .click();
  await page.getByLabel("Ficheros del banco").setInputFiles({
    name: "faltan.xls",
    mimeType: "application/vnd.ms-excel",
    buffer: openbankAccountFile(),
  });
  // The file has no lines: what it declares missed is said on the Recurring screen.
  await expect(
    page.getByRole("list", { name: "Subidos ahora" }).locator(".file-result"),
  ).toHaveText(
    "Subido faltan.xls a Openbank: 0 líneas leídas, 0 juntadas y 0 movimientos nuevos.Nada cambia en el presupuesto.",
  );
  await openSettings(page, "Recurrentes");
  const row = page
    .getByRole("list", { name: "Pagos recurrentes" })
    .getByRole("listitem")
    .filter({ hasText: name });
  await expect(row).toHaveText("Cuota12,50 €Día 1OcioNo llegó en diciembreYa no lo pago");
  await page.screenshot({ path: screenshot(testInfo, "recurring-missed"), fullPage: true });

  await row.getByRole("button", { name: `Ya no lo pago ${name}` }).click();
  await expect(page.getByRole("status").filter({ hasText: `Ya no pagas «${name}»` })).toBeVisible();
  await expect(row).toHaveCount(0);

  // Undo brings it back, and the button goes away.
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(row).toContainText("No llegó en");
  await expect(page.getByRole("button", { name: "Deshacer el último cambio" })).toHaveCount(0);
});
