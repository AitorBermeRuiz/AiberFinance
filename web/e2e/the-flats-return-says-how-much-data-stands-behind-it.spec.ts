import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// The demo's accounts start in 2026-11 though its flat has years of movements, so how many months
// count, and whether the capital is written, depend on the run's day and on what other specs
// leave: the card is read as any of its honest answers.
test("the return card reads a percentage, the months missing or the capital to write", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();

  const card = page.getByRole("region", { name: "Rendimiento" });
  await expect(card.locator(".total")).toHaveText(
    /^(-?\d+,\d{2} %|Faltan? \d+ mes(es)?|Apunta lo puesto para ver el rendimiento)$/,
  );
  await page.screenshot({ path: screenshot(testInfo, "piso-return"), fullPage: true });
});
