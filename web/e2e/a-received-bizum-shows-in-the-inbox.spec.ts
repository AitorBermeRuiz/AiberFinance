import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

test("a received Bizum is pending in the inbox with its contact, memo and proposal", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: this one writes a memo of its own.
  const memo = `Cena ${testInfo.project.name}`;
  // Made-up notice in the exact shape Openbank sends; it has no date: it is dated on arrival.
  const bizumReceived = `Has recibido un Bizum de 25,00  EUR de Ana López G. por ${memo}`;
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: bizumReceived },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });

  await page.goto("/");

  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: memo });
  await expect(row).toContainText("Ana López G.");
  await expect(row).toContainText(/(?<!-)25,00\s€/); // money in: no minus sign
  // The demo store spends more than 25 € most days: it is the refund of one of those.
  await expect(row).toContainText("Reembolso");
  await page.screenshot({ path: screenshot(testInfo, "inbox-bizum"), fullPage: true });
});
