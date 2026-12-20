import type { Locator, Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox, today } from "./service.ts";
import { expect, test } from "./test.ts";

// Every spec and screen size shares one store and may run at once: this one buys at merchants of
// its own, at times that keep them in order, and skips whatever else waits before them, so it
// needs no empty inbox. The card changes only when the inbox is read again, which happens after
// each change: so a test waits for the change to show before it looks at the card again.
const CONFIRMED_IN_TIME = { timeout: 15_000 };

/** Opens the one-by-one view and waits until its card is settled: the categories have arrived,
 * so the row no longer changes under the finger. */
async function openOneByOne(page: Page) {
  await openInbox(page);
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  await expect(
    card.getByRole("button", { name: /Cambiar categoría|Es un ingreso|Es un traspaso/ }).first(),
  ).toBeVisible();
  return card;
}

/** Skips whatever the card shows until it shows this merchant. */
async function skipUntil(card: Locator, merchant: string) {
  const row = card.getByRole("listitem").first();
  for (let tries = 0; tries < 60 && !(await row.innerText()).includes(merchant); tries++) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }
  await expect(row).toContainText(merchant);
}

/** Drags the card the way a finger would: across it, by dx pixels. */
async function swipe(page: Page, dx: number | "past the edge") {
  const region = page.getByRole("region", { name: "Una a una" });
  // At the top of the screen, so the point we press is on the card whatever the page scrolled to.
  await region.evaluate((element) => element.scrollIntoView({ block: "start" }));
  const box = await region.boundingBox();
  if (!box) throw new Error("no card to swipe");
  const y = box.y + 20; // on the card's first line, which is text
  const x = box.x + box.width / 2;
  // Past the edge: released outside the card, as a long natural swipe is, yet on the screen:
  // a release beyond the viewport reached the card on one CI run and not on the next.
  const screenWidth = page.viewportSize()?.width ?? box.x + box.width + 20;
  const across =
    dx === "past the edge" ? Math.min(box.x + box.width + 12, screenWidth - 2) - x : dx;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x + across / 2, y + 2, { steps: 6 });
  await page.mouse.move(x + across, y + 2, { steps: 6 });
  await page.mouse.up();
}

test("three movements are reviewed one by one: swipe right confirms, swipe left corrects, Skip moves on", async ({
  page,
  request,
}, testInfo) => {
  const name = testInfo.project.name.toUpperCase();
  const [confirmed, corrected, skipped] = [
    `UNA A UNA ${name} AA`,
    `UNA A UNA ${name} BB`,
    `UNA A UNA ${name} CC`,
  ];
  await capturePurchase(request, confirmed, "6,15", "00:01");
  await capturePurchase(request, corrected, "6,25", "00:02");
  await capturePurchase(request, skipped, "6,35", "00:03");
  const card = await openOneByOne(page);
  const skip = card.getByRole("button", { name: "Saltar" });

  await skipUntil(card, confirmed);
  await page.screenshot({ path: screenshot(testInfo, "inbox-one-by-one"), fullPage: true });
  await swipe(page, 160);
  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${confirmed} 6,15 € del ${today}` }),
  ).toBeVisible(CONFIRMED_IN_TIME);
  // Until the inbox is read again the card still shows what was confirmed: skipping now would
  // skip the next one instead.
  await expect(card).not.toContainText(confirmed);

  await skipUntil(card, corrected);
  await swipe(page, -160);
  await card.getByLabel("Categoría").selectOption("Ocio");
  await page.screenshot({
    path: screenshot(testInfo, "inbox-one-by-one-correcting"),
    fullPage: true,
  });
  await card.getByRole("button", { name: "Guardar y confirmar" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: `Confirmado ${corrected} 6,25 € del ${today} en Ocio.` }),
  ).toBeVisible(CONFIRMED_IN_TIME);
  await expect(card).not.toContainText(corrected);

  await skipUntil(card, skipped);
  await skip.click();
  await expect(card).not.toContainText(skipped);
  // Skipped is not done: it still waits in the view by expense.
  await page.getByRole("button", { name: "Por gasto" }).click();
  await expect(
    page
      .getByRole("list", { name: "Por revisar" })
      .getByRole("listitem")
      .filter({ hasText: skipped }),
  ).toBeVisible(CONFIRMED_IN_TIME);
});

test("the one-by-one card has a button for each gesture", async ({ page, request }, testInfo) => {
  const merchant = `UNA A UNA BOTONES ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "6,45");
  const card = await openOneByOne(page);
  await skipUntil(card, merchant);

  await card.getByRole("button", { name: "Confirmar" }).click();

  await expect(page.getByRole("status").filter({ hasText: `Confirmado ${merchant}` })).toBeVisible(
    CONFIRMED_IN_TIME,
  );
});

test("a swipe released beyond the card's edge still confirms", async ({
  page,
  request,
}, testInfo) => {
  const merchant = `UNA A UNA BORDE ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "6,55", "00:04");
  const card = await openOneByOne(page);
  await skipUntil(card, merchant);

  await swipe(page, "past the edge");

  await expect(page.getByRole("status").filter({ hasText: `Confirmado ${merchant}` })).toBeVisible(
    CONFIRMED_IN_TIME,
  );
});
