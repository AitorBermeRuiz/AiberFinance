import type { APIRequestContext, Page, TestInfo } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox, todayAt } from "./service.ts";
import { expect, test } from "./test.ts";

// Every spec and screen size shares one store: each question has amounts no other spec uses
// around today, so the hand entry and the notice form exactly this one question.
const AMOUNTS = {
  same: { iphone: [-1357, "13,57"], mac: [-1468, "14,68"] },
  two: { iphone: [-1579, "15,79"], mac: [-1681, "16,81"] },
} as const;

/** Enters by hand, then captures the same purchase's notice; answers the inbox's question card. */
async function ask(
  page: Page,
  request: APIRequestContext,
  testInfo: TestInfo,
  which: keyof typeof AMOUNTS,
) {
  const project = testInfo.project.name as "iphone" | "mac";
  const [cents, paid] = AMOUNTS[which][project];
  const merchant = `PANADERIA EJEMPLO ${which.toUpperCase()} ${project.toUpperCase()}`;
  const answer = await request.post("/api/movements", {
    data: {
      account: "Openbank",
      amount_cents: cents,
      date: todayAt("00:00").slice(0, 10),
      memo: `pan del ${which} ${project}`,
      category: "Alimentación",
    },
  });
  expect(answer.ok()).toBe(true);
  await capturePurchase(request, merchant, paid);

  await openInbox(page);
  return page.getByRole("listitem", { name: `¿Es el que apuntaste? ${merchant}` });
}

test("a notice is joined with the movement entered by hand", async ({
  page,
  request,
}, testInfo) => {
  const card = await ask(page, request, testInfo, "same");
  await expect(card).toContainText("Alimentación");
  await page.screenshot({ path: screenshot(testInfo, "inbox-same-as"), fullPage: true });

  await card.getByRole("button", { name: "Es el mismo" }).click();

  await expect(card).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Juntado el aviso con" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Deshacer el último cambio" })).toBeVisible();
  await page.screenshot({ path: screenshot(testInfo, "inbox-same-as-joined"), fullPage: true });
});

test("a notice and a hand entry are kept as two", async ({ page, request }, testInfo) => {
  const card = await ask(page, request, testInfo, "two");

  await card.getByRole("button", { name: "Son dos" }).click();

  await expect(card).toHaveCount(0);
  await expect(page.getByRole("status").filter({ hasText: "Son dos:" })).toBeVisible();
});
