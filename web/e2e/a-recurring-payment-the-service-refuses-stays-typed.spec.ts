import { openSettings } from "./service.ts";
import { expect, test } from "./test.ts";

test("a recurring payment added twice is refused, stays typed and offers nothing to undo", async ({
  page,
}) => {
  const text = "CUOTA REPETIDA";
  await page.goto("/");
  await openSettings(page, "Recurrentes");
  const open = page.getByRole("button", { name: "Añadir pago recurrente" });
  const form = page.getByRole("form", { name: "Nuevo pago recurrente" });
  const undo = page.getByRole("button", { name: "Deshacer el último cambio" });
  const add = async () => {
    await open.click();
    await form.getByLabel("Texto del cargo").fill(text);
    await form.getByLabel("Importe").fill("9,37");
    await form.getByRole("button", { name: "Añadir pago" }).click();
  };

  await add();
  await expect(form).toHaveCount(0);
  await expect(undo).toBeVisible();

  await add();
  await expect(
    page.getByRole("status").filter({ hasText: `Ya hay una regla para «${text}» sin importe.` }),
  ).toBeVisible();
  await expect(form.getByLabel("Texto del cargo")).toHaveValue(text);
  await expect(undo).toHaveCount(0);
});
