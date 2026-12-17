import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { openInbox } from "./service.ts";

test("a received Bizum is pending in the inbox with its contact, memo and proposal", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: this one writes a memo of its own. It names
  // the demo's petrol station, which no other spec buys at: the payment stays its refund when
  // another spec's purchase arrives and the pending payments are searched again.
  const memo = `Mitad gasolinera ${testInfo.project.name === "iphone" ? 1 : 2}`;
  // Made-up notice in the exact shape Openbank sends; it has no date: it is dated on arrival.
  const bizumReceived = `Has recibido un Bizum de 25,00  EUR de Ana López G. por ${memo}`;
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: bizumReceived },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });

  await openInbox(page);

  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: memo });
  await expect(row).toContainText("Ana López G.");
  await expect(row).toContainText(/(?<!-)25,00\s€/); // money in: no minus sign
  // Every petrol of the demo store costs more than 25 €: it is the refund of the latest.
  await expect(row).toContainText("Reembolso");
  await page.screenshot({ path: screenshot(testInfo, "inbox-bizum"), fullPage: true });
});
