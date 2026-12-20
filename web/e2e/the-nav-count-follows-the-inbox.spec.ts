import { capturePurchase, openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

test("the count beside Bandeja is read again on the way back, after a notice arrived on another screen", async ({
  page,
  request,
}) => {
  await openInbox(page);
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const pending = page.getByRole("status").first();
  // The demo store's eight pending purchases.
  await expect(pending).toHaveText("8 por revisar");
  await expect(nav.getByRole("button", { name: "Bandeja" })).toHaveText("Bandeja8");
  await nav.getByRole("button", { name: "Presupuesto" }).click();
  await capturePurchase(request, "KIOSCO CONTADOR", "4,29");

  await nav.getByRole("button", { name: "Bandeja" }).click();

  await expect(pending).toHaveText("9 por revisar");
  await expect(nav.getByRole("button", { name: "Bandeja" })).toHaveText("Bandeja9");
});
