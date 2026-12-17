import { expect, test } from "@playwright/test";
import { capturePurchase, openInbox } from "./service.ts";

test("the count beside Bandeja is read again on the way back, after a notice arrived on another screen", async ({
  page,
  request,
}, testInfo) => {
  await openInbox(page);
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText(/por revisar/);
  await nav.getByRole("button", { name: "Presupuesto" }).click();
  await capturePurchase(request, `KIOSCO CONTADOR ${testInfo.project.name.toUpperCase()}`, "4,29");

  // Other specs change the shared store meanwhile, and the nav count and the inbox are two
  // reads of it, so one change between them leaves them apart until the next read. Each try
  // is a fresh way back, with two new reads: once the store is quiet for one, they agree.
  await expect
    .poll(async () => {
      await nav.getByRole("button", { name: "Presupuesto" }).click();
      await nav.getByRole("button", { name: "Bandeja" }).click();
      await expect(pending).toHaveText(/por revisar/);
      const shown = (await pending.textContent())?.split(" ")[0];
      return (
        (await nav.getByRole("button", { name: "Bandeja" }).textContent()) === `Bandeja${shown}`
      );
    })
    .toBe(true);
});
