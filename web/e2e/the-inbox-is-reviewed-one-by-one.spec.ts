import { expect, type Page, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";
import { capturePurchase, today } from "./service.ts";

// Every spec and screen size shares one store and may run at once: this one buys at three
// merchants of its own, at times that keep them in order, and skips whatever else waits before them, so it needs no empty inbox.

/** Drags the card the way a finger would: across it, by dx pixels. */
async function swipe(page: Page, dx: number | "past the edge") {
  const box = await page.getByRole("region", { name: "Una a una" }).boundingBox();
  if (!box) throw new Error("no card to swipe");
  const y = box.y + 40;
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
  await page.goto("/");
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  const skip = card.getByRole("button", { name: "Saltar" });
  const showing = async (merchant: string) => {
    // Oldest first: whatever waits before it is skipped.
    for (let tries = 0; tries < 60 && !(await card.getByText(merchant).count()); tries++) {
      await skip.click();
    }
    await expect(card).toContainText(merchant);
  };

  await showing(confirmed);
  await page.screenshot({ path: screenshot(testInfo, "inbox-one-by-one"), fullPage: true });
  await swipe(page, 160);
  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${confirmed} 6,15 € del ${today}` }),
  ).toBeVisible();

  await showing(corrected);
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
  ).toBeVisible();

  await showing(skipped);
  await skip.click();
  await expect(card).not.toContainText(skipped);
  // Skipped is not done: it still waits in the view by expense.
  await page.getByRole("button", { name: "Por gasto" }).click();
  await expect(
    page
      .getByRole("list", { name: "Por revisar" })
      .getByRole("listitem")
      .filter({ hasText: skipped }),
  ).toBeVisible();
});

test("the one-by-one card has a button for each gesture", async ({ page, request }, testInfo) => {
  const merchant = `UNA A UNA BOTONES ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "6,45");
  await page.goto("/");
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  for (let tries = 0; tries < 60 && !(await card.getByText(merchant).count()); tries++) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }

  await card.getByRole("button", { name: "Confirmar" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${merchant}` }),
  ).toBeVisible();
});

test("a swipe released beyond the card's edge still confirms", async ({
  page,
  request,
}, testInfo) => {
  const merchant = `UNA A UNA BORDE ${testInfo.project.name.toUpperCase()}`;
  await capturePurchase(request, merchant, "6,55", "00:04");
  await page.goto("/");
  await page.getByRole("button", { name: "Una a una" }).click();
  const card = page.getByRole("region", { name: "Una a una" });
  for (let tries = 0; tries < 60 && !(await card.getByText(merchant).count()); tries++) {
    await card.getByRole("button", { name: "Saltar" }).click();
  }

  await swipe(page, "past the edge");

  await expect(
    page.getByRole("status").filter({ hasText: `Confirmado ${merchant}` }),
  ).toBeVisible();
});
