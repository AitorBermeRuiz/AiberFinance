import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox, today } from "./service.ts";

test("the AI's alternative to the proposal confirms the purchase in its category with one tap", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: a restaurant of this project's own, which the
  // demo AI puts in Alimentación. Its first purchase, confirmed in Ocio, makes memory propose Ocio.
  const merchant = `RESTAURANTE ${testInfo.project.name.toUpperCase()}`;
  const first = await capturePurchase(request, `${merchant} CIUDAD ES`, "8,10");
  const chosen = await request.put(`/api/movements/${first}/splits`, {
    data: { category: "Ocio", note: "" },
  });
  expect(chosen.ok()).toBe(true);

  await capturePurchase(request, `${merchant} OTRA ES`, "9,30");
  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: `${merchant} OTRA ES` });
  await expect(row).toContainText(`La última vez en ${merchant} OTRA ES fue Ocio.`);
  const alternative = row.getByRole("button", { name: "Alimentación, según la IA" });
  await expect(alternative).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-ai-alternative"), fullPage: true });
  await alternative.click();

  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Confirmado ${merchant} OTRA ES 9,30 € del ${today} en Alimentación.` }),
  ).toBeVisible();
  await expect(row).toHaveCount(0);
});
