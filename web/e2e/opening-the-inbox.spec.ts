import { expect, test } from "@playwright/test";

test("a fresh store shows the inbox with nothing to review", async ({ page }, testInfo) => {
  const inboxRead = page.waitForResponse("**/api/inbox");

  await page.goto("/");

  // The empty state must come from the real service, read through the page's own origin.
  const response = await inboxRead;
  expect(response.status()).toBe(200);
  expect(new URL(response.url()).origin).toBe(new URL(page.url()).origin);
  await expect(page.getByRole("heading", { name: "Bandeja" })).toBeVisible();
  await expect(page.getByText("Nada que revisar")).toBeVisible();

  await page.screenshot({ path: `screenshots/inbox-${testInfo.project.name}.png`, fullPage: true });
});
