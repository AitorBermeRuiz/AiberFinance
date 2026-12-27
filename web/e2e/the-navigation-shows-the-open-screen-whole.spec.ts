import { expect, test } from "./test.ts";

test("a screen opened from another one shows whole in the navigation, with its count", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: /^Revisar \d+ gastos? pendientes?$/ }).click();

  const open = page.getByRole("navigation", { name: "Pantallas" }).locator("[aria-current]");
  await expect(open).toHaveText(/^Bandeja\d+$/);
  await expect(open).toBeInViewport({ ratio: 1 });
});
