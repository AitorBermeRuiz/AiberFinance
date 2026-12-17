import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox } from "./service.ts";

test("a rule added from a pending expense confirms every one it matches, and is undone", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: the rule's text is this project's merchant's.
  const text = `BANDEJA ${testInfo.project.name.toUpperCase()}`;
  const sentence = `Todo gasto en ${text} es Alimentación`;
  await capturePurchase(request, `${text} CIUDAD ES`, "4,20");
  await capturePurchase(request, `${text} OTRA ES`, "5,60");
  await openInbox(page);
  const pending = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: text });
  await expect(pending).toHaveCount(2);

  const first = pending.filter({ hasText: `${text} CIUDAD ES` });
  await first.getByRole("button", { name: "Añadir regla" }).click();
  await first.getByLabel("Categoría").selectOption("Alimentación");
  await expect(first).toContainText(sentence);
  await page.screenshot({ path: screenshot(testInfo, "inbox-add-rule"), fullPage: true });
  await first.getByRole("button", { name: "Crear regla" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Creada la regla «${sentence}».` }),
  ).toBeVisible();
  await expect(pending).toHaveCount(0);

  // Undone, the rule is gone and both expenses are pending again.
  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();
  await expect(pending).toHaveCount(2);
});
