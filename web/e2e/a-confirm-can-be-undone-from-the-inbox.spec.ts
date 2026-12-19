import { expect, test } from "@playwright/test";
import { recentChanges } from "./recent-changes.ts";
import { screenshot } from "./screenshot.ts";
import { openInbox } from "./service.ts";

// Today in Madrid as the notice writes it ("08/12"); en-GB keeps the day's leading zero.
const today = new Intl.DateTimeFormat("en-GB", {
  day: "2-digit",
  month: "2-digit",
  timeZone: "Europe/Madrid",
}).format(new Date());

test("a confirmed purchase goes back to the inbox when its confirm is undone", async ({
  page,
  request,
}, testInfo) => {
  // Every spec and screen size shares one store: this one buys at a merchant of its own.
  const merchant = `SUPERMERCADO DESHACER ${testInfo.project.name.toUpperCase()}`;
  // Made-up notice in the exact shape Openbank sends; card **0000 is the demo debit card.
  const cardPurchase = `Openbank info: pago con tu tarjeta **0000 el ${today} 00:00 por 7,15 EUR en ${merchant}.`;
  const answer = await request.post("/api/capture/notices", {
    data: { source: "openbank", raw_text: cardPurchase },
    headers: { "X-Api-Token": process.env.AIBERFINANCE_E2E_CAPTURE_TOKEN ?? "" },
  });
  expect(await answer.json()).toMatchObject({ status: "created" });

  await openInbox(page);
  const row = page
    .getByRole("list", { name: "Por revisar" })
    .getByRole("listitem")
    .filter({ hasText: merchant });
  // The recent changes start closed, their count always showing; the choice is remembered.
  const fold = page.locator("details.changes");
  await expect(fold).not.toHaveAttribute("open", "");
  await expect(fold.locator("summary")).toContainText("Cambios recientes");
  const changes = await recentChanges(page);
  // The choice is stored when the browser reports the toggle, a moment after the click.
  await expect(fold).toHaveAttribute("open", "");
  await expect.poll(() => page.evaluate(() => localStorage.length)).toBeGreaterThan(0);
  await page.reload();
  await openInbox(page);
  await expect(fold).toHaveAttribute("open", "");
  const confirmed = `Confirmado ${merchant} 7,15`;

  // Undo from the summary the confirm leaves.
  await row.getByRole("button", { name: "Confirmar" }).click();
  await expect(page.getByRole("status").filter({ hasText: confirmed })).toBeVisible();
  await expect(row).toHaveCount(0);
  await page.screenshot({ path: screenshot(testInfo, "inbox-confirmed"), fullPage: true });

  await page.getByRole("button", { name: "Deshacer el último cambio" }).click();

  await expect(
    page.getByRole("status").filter({ hasText: `Deshecho: ${confirmed}` }),
  ).toBeVisible();
  await expect(row).toContainText("Otros");
  await expect(changes.filter({ hasText: `Deshecho: ${confirmed}` })).toHaveCount(1);
  await expect(
    // an undo cannot be undone: the owner confirms again instead
    changes.filter({ hasText: `Deshecho: ${confirmed}` }).getByRole("button"),
  ).toHaveCount(0);
  await expect(
    changes.filter({ hasText: confirmed }).filter({ hasNotText: "Deshecho:" }),
  ).toContainText("Ya deshecho");
  await page.screenshot({ path: screenshot(testInfo, "inbox-undone"), fullPage: true });

  // Undo from the list of recent changes.
  await row.getByRole("button", { name: "Confirmar" }).click();
  await expect(row).toHaveCount(0);
  await changes
    .filter({ hasText: confirmed })
    .filter({ hasNotText: "Deshecho:" })
    .getByRole("button", { name: "Deshacer" })
    .click();

  await expect(row).toContainText("Otros");
});
