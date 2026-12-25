import { capturePurchase, hold, openInbox } from "./service.ts";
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

test("the count beside Bandeja, the one in it and the one on the Resumen are one read, so they never disagree", async ({
  page,
  request,
}) => {
  await openInbox(page);
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const beside = nav.getByRole("button", { name: "Bandeja" });
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText("8 por revisar");
  await nav.getByRole("button", { name: "Presupuesto" }).click();
  await capturePurchase(request, "KIOSCO UNICO", "3,17");
  const inbox = await hold(page, "**/api/inbox");

  await beside.click();

  // The answer with the new notice has not arrived: neither place knows of it yet.
  await expect(pending).toHaveText("8 por revisar");
  await expect(beside).toHaveText("Bandeja8");
  expect(inbox.asked).toBe(1);
  inbox.release();
  await expect(pending).toHaveText("9 por revisar");
  await expect(beside).toHaveText("Bandeja9");

  await nav.getByRole("button", { name: "Resumen", exact: true }).click();
  await expect(page.getByText("Por revisar, aparte del cuadre: 9")).toBeVisible();
});

test("the Bandeja read again after a change is not taken away by a later read that fails", async ({
  page,
}) => {
  await openInbox(page);
  const pending = page.getByRole("status").first();
  await expect(pending).toHaveText("8 por revisar");
  // Every read asked after the first one that knows of the change fails.
  let known = false;
  await page.route("**/api/inbox", async (route) => {
    if (known) return route.fulfill({ status: 500, body: "{}" });
    const response = await route.fetch();
    if ((await response.json()).count === 7) known = true;
    await route.fulfill({ response });
  });
  const confirm = page.getByRole("button", { name: "Confirmar" }).first();
  await confirm.click();

  await expect(pending).toHaveText("7 por revisar");
  // Enabled again: the change has ended, and what the app reads then has been asked.
  await expect(confirm).toBeEnabled();
  await page.waitForLoadState("networkidle");
  await expect(pending).toHaveText("7 por revisar");
});
