import { capturePurchase, openInbox } from "./service.ts";
import { expect, test } from "./test.ts";

test("a late failure of a category picked before does not replace the answer of the same one picked again", async ({
  page,
  request,
}) => {
  const merchant = "PAPELERIA EJEMPLO";
  await capturePurchase(request, merchant, "6,15");
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  await row.getByRole("button", { name: "Añadir regla" }).click();
  await row.getByLabel("Categoría").selectOption("Ocio");
  const sentence = row.getByText(/Todo gasto en .* es Alimentación/);
  await expect(row.getByText(/Todo gasto en .* es Ocio/)).toBeVisible();

  let fail = () => {};
  const failed = new Promise<void>((resolve) => {
    fail = resolve;
  });
  const alimentacion = "**/rule-suggestion?category=Alimentaci%C3%B3n";
  const first = page.waitForRequest(alimentacion);
  await page.route(
    alimentacion,
    async (route) => {
      await failed;
      await route.fulfill({ status: 500 });
    },
    { times: 1 },
  );
  await row.getByLabel("Categoría").selectOption("Alimentación");
  await first;
  await row.getByLabel("Categoría").selectOption("Ocio");
  await row.getByLabel("Categoría").selectOption("Alimentación");
  await expect(sentence).toBeVisible();

  const late = page.waitForResponse((response) => response.status() === 500);
  fail();
  await late;
  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 200)));
  expect(await sentence.count()).toBe(1);
});
