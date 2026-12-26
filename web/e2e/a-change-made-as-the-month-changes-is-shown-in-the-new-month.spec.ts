import { hold } from "./service.ts";
import { expect, test } from "./test.ts";

test("a change answered once the Cuadre shows another month reads that month again", async ({
  page,
}) => {
  // Every month has an amount to separate, so there is a change to send.
  await page.route("**/api/reconciliation*", async (route) => {
    const response = await route.fetch();
    const answer = await response.json();
    answer.accounts[0].corrected_amounts = [
      {
        id: 1,
        date: `${answer.month}-10`,
        text: "Taller Ejemplo",
        amount_cents: -2107,
        notice_amount_cents: -2027,
      },
    ];
    await route.fulfill({ response, json: answer });
  });
  await page.goto("/");
  await page.getByRole("button", { name: "Cuadre" }).click();
  await page.getByLabel("Mes").fill("2026-11");
  const separate = page.getByRole("button", { name: "Separar" });
  await expect(separate).toBeEnabled();

  const change = await hold(page, "**/api/movements/1/unjoin");
  await separate.click();
  await expect.poll(() => change.asked).toBe(1);
  await page.getByLabel("Mes").fill("2026-10");
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
  await expect(page.getByLabel("Mes")).toHaveValue("2026-10");

  const readAgain = page.waitForRequest("**/api/reconciliation?month=2026-10");
  change.release();
  await readAgain;
});
