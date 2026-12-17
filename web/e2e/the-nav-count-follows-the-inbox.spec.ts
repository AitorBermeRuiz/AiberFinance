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

  await nav.getByRole("button", { name: "Bandeja" }).click();
  await expect(pending).toHaveText(/por revisar/);
  // Other specs change the shared store meanwhile: the count must end up as the inbox says.
  await expect
    .poll(async () => {
      const shown = (await pending.textContent())?.split(" ")[0];
      return (
        (await nav.getByRole("button", { name: "Bandeja" }).textContent()) === `Bandeja${shown}`
      );
    })
    .toBe(true);
});
