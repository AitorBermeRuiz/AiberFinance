import { expect, test } from "./test.ts";

test("another month of the Cuadre starts blank, after a failed one and after clearing it", async ({
  page,
}) => {
  let release = () => {};
  const released = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/reconciliation?month=2026-10", (route) =>
    route.fulfill({ status: 500 }),
  );
  await page.route("**/api/reconciliation?month=2026-09", async (route) => {
    await released;
    await route.continue();
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Cuadre" }).click();
  const account = page.getByRole("heading", { name: "Openbank" }).first();
  await expect(account).toBeVisible();
  const failure = page.getByText("No se ha podido leer el Cuadre.");
  const reading = page.locator('section[aria-busy="true"]');

  await page.getByLabel("Mes").fill("2026-10");
  await expect(failure).toBeVisible();
  await page.getByLabel("Mes").fill("2026-09");
  await expect(reading).toHaveCount(1);
  await expect(failure).toHaveCount(0);
  release();
  await expect(account).toBeVisible();

  await page.route("**/api/reconciliation", () => {}); // Never answered.
  await page.getByLabel("Mes").fill("");
  await expect(reading).toHaveCount(1);
  await expect(account).toHaveCount(0);
});

test("a month left and picked again before the other answers is read before it is shown", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Cuadre" }).click();
  await page.getByLabel("Mes").fill("2026-11");
  const account = page.getByRole("heading", { name: "Openbank" }).first();
  await expect(account).toBeVisible();
  await page.route("**/api/reconciliation?month=*", () => {}); // Never answered.

  await page.getByLabel("Mes").fill("2026-10");
  await expect(account).toHaveCount(0);
  await page.getByLabel("Mes").fill("2026-11");
  await expect(page.locator('section[aria-busy="true"]')).toHaveCount(1);
  await expect(account).toHaveCount(0);
});
