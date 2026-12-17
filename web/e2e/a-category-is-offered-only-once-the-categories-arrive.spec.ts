import { expect, test } from "@playwright/test";
import { capturePurchase, hold, openInbox, today } from "./service.ts";

test("while the categories are on their way no category can be chosen, and then the proposed one is offered", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: this one buys at a merchant of its own, for
  // less than any other spec's payment, which then cannot land on it.
  const merchant = `CATEGORIAS LENTAS ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "5,40");
  const categories = await hold(page, "**/api/categories");
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });

  // What is proposed can be confirmed meanwhile; a picker with nothing in it is not offered.
  await expect(row.getByRole("button", { name: "Confirmar" })).toBeVisible();
  await expect(row.getByRole("button", { name: "Cambiar categoría" })).toHaveCount(0);
  // Nor is the form to enter a movement, which chooses among them.
  await page.getByRole("button", { name: "Apuntar un movimiento" }).click();
  await expect(page.getByRole("heading", { name: "Apuntar un movimiento" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Apuntar", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Bandeja" }).click();
  await expect(row.getByRole("button", { name: "Confirmar" })).toBeVisible();
  await expect(row.getByRole("button", { name: "Cambiar categoría" })).toHaveCount(0);

  categories.release();
  await row.getByRole("button", { name: "Cambiar categoría" }).click();

  // The picker shows what was proposed, and saving it untouched sends exactly that.
  await expect(row.getByLabel("Categoría")).toHaveValue("Otros");
  await row.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Confirmado ${merchant} 5,40 € del ${today} en Otros.` }),
  ).toBeVisible();
});
