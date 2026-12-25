import type { Locator, Page } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, openInbox, today } from "./service.ts";
import { expect, test } from "./test.ts";

// The card shows the oldest first: the demo store's eight pending purchases, then this file's,
// bought today at times that keep them in order. The card changes only when the inbox is read
// again, which happens after each change: so a test waits for the change to show before it looks
// at the card again.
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

/** Skips the card "times" times, after which it shows this merchant. */
async function skipTo(card: Locator, times: number, merchant: string) {
  for (let skipped = 0; skipped < times; skipped++) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }
  await expect(card.getByRole("listitem").first()).toContainText(merchant);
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
  const [confirmed, corrected, skipped] = ["UNA A UNA AA", "UNA A UNA BB", "UNA A UNA CC"];
  await capturePurchase(request, confirmed, "6,15", "00:01");
  await capturePurchase(request, corrected, "6,25", "00:02");
  await capturePurchase(request, skipped, "6,35", "00:03");
  const card = await openOneByOne(page);
  const skip = card.getByRole("button", { name: "Saltar" });

  await skipTo(card, 8, confirmed);
  await page.screenshot({ path: screenshot(testInfo, "inbox-one-by-one"), fullPage: true });
  await swipe(page, 160);
  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${confirmed} 6,15 € del ${today}` }),
  ).toBeVisible(CONFIRMED_IN_TIME);
  // Until the inbox is read again the card still shows what was confirmed: skipping now would
  // skip the next one instead.
  await expect(card).not.toContainText(confirmed);

  await skipTo(card, 0, corrected);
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

  await skipTo(card, 0, skipped);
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

test("the one-by-one card has a button for each gesture", async ({ page, request }) => {
  const merchant = "UNA A UNA BOTONES";
  await capturePurchase(request, merchant, "6,45");
  const card = await openOneByOne(page);
  await skipTo(card, 8, merchant);

  await card.getByRole("button", { name: "Confirmar" }).click();

  await expect(page.getByRole("status").filter({ hasText: `Confirmado ${merchant}` })).toBeVisible(
    CONFIRMED_IN_TIME,
  );
});

test("a swipe released beyond the card's edge still confirms", async ({ page, request }) => {
  const merchant = "UNA A UNA BORDE";
  await capturePurchase(request, merchant, "6,55", "00:04");
  const card = await openOneByOne(page);
  await skipTo(card, 8, merchant);

  await swipe(page, "past the edge");

  await expect(page.getByRole("status").filter({ hasText: `Confirmado ${merchant}` })).toBeVisible(
    CONFIRMED_IN_TIME,
  );
});

test("an undone confirm brings its card back, and starting again starts on the oldest", async ({
  page,
}) => {
  const card = await openOneByOne(page);
  const shown = card.locator(".merchant").first();
  const left = card.getByText(/Quedan \d+/);
  const count = Number((await left.innerText()).match(/\d+/)?.[0]);
  const oldest = await card.getByRole("listitem").first().innerText();
  const merchant = await shown.innerText();

  await card.getByRole("button", { name: "Confirmar" }).click();
  await expect(left).toContainText(`Quedan ${count - 1}.`, CONFIRMED_IN_TIME);
  await page.getByRole("button", { name: "Deshacer" }).first().click();
  await expect(left).toContainText(`Quedan ${count}.`, CONFIRMED_IN_TIME);
  await expect(shown).toHaveText(merchant);

  for (let skipped = 0; skipped < count; skipped++) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }
  await card.getByRole("button", { name: "Volver a empezar" }).click();
  await expect(card.getByRole("listitem").first()).toHaveText(oldest, { useInnerText: true });
});

test("a swipe confirms nothing when the card changes under the finger", async ({ page }) => {
  const card = await openOneByOne(page);
  const first = card.getByRole("listitem").first();
  await expect(card.getByRole("button", { name: "Confirmar" })).toBeEnabled();
  const seen = await first.innerText();
  const sent: string[] = [];
  page.on("request", (request) => {
    if (request.method() !== "GET") sent.push(request.url());
  });

  // Read again without its first movement, as when another device confirmed it.
  await page.route("**/api/inbox", async (route) => {
    const response = await route.fetch();
    const inbox = await response.json();
    const [, ...movements] = inbox.movements;
    await route.fulfill({ response, json: { ...inbox, movements } });
  });
  const box = await card.boundingBox();
  if (!box) throw new Error("no card to swipe");
  const x = box.x + box.width / 2;
  await page.mouse.move(x, box.y + 20);
  await page.mouse.down();
  // By keyboard, so the finger stays down.
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  await nav.getByRole("button", { name: "Bandeja" }).focus();
  await page.keyboard.press("Enter");
  await expect.poll(() => first.innerText()).not.toBe(seen);
  await expect(card.getByRole("button", { name: "Confirmar" })).toBeEnabled();
  await page.mouse.move(x + 160, box.y + 20, { steps: 6 });
  await page.mouse.up();

  await page.evaluate(() => new Promise((resolve) => setTimeout(resolve, 300)));
  expect(sent).toEqual([]);
});
