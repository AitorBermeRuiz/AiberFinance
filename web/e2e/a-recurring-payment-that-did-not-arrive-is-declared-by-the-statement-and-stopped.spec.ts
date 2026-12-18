import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { openbankAccountFile } from "./service.ts";

const todayNumber = Number(
  new Intl.DateTimeFormat("en-GB", { day: "numeric", timeZone: "Europe/Madrid" }).format(
    new Date(),
  ),
);

test("a payment missing from a statement reads «No llegó» and is stopped with «Ya no lo pago»", async ({
  page,
  request,
}, testInfo) => {
  // A payment due on the 1st is five days late only from the 6th: before, no statement can say it.
  test.skip(
    todayNumber < 6,
    "A statement downloaded before the 6th cannot declare the 1st missed.",
  );
  // Both sizes share one store and may run at once: each has a payment of its own.
  const size = testInfo.project.name;
  const name = `Cuota ${size}`;
  const added = await request.post("/api/recurring", {
    data: {
      match_text: `CUOTA ${size.toUpperCase()} EJEMPLO`,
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
    name: `faltan-${size}.xls`,
    mimeType: "application/vnd.ms-excel",
    buffer: openbankAccountFile(),
  });
  // The other size's upload may have declared this payment missed first: only the Recurring
  // screen is certain to say it (the upload's own summary is held by the service tests).
  await expect(page.getByRole("list", { name: "Subidos ahora" })).toContainText(
    "Subido faltan-" + size,
  );
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Recurrentes" })
    .click();
  const row = page
    .getByRole("list", { name: "Pagos recurrentes" })
    .getByRole("listitem")
    .filter({ hasText: name });
  await expect(row).toContainText("No llegó en");
  await page.screenshot({ path: screenshot(testInfo, "recurring-missed"), fullPage: true });

  await row.getByRole("button", { name: `Ya no lo pago ${name}` }).click();
  await expect(page.getByRole("status").filter({ hasText: `Ya no pagas «${name}»` })).toBeVisible();
  await expect(row).toHaveCount(0);

  // Undo brings it back, and the button goes away.
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(row).toContainText("No llegó en");
  await expect(page.getByRole("button", { name: "Deshacer el último cambio" })).toHaveCount(0);
});
