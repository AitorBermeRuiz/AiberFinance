import { expect, test } from "@playwright/test";
import { screenshot } from "./screenshot.ts";

// The demo holds years of the flat, so twelve months are there; whether the capital is written
// depends on what other specs leave, so the card is read as either of its two honest answers.
test("the return card reads a percentage or points to the capital to write", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();

  const card = page.getByRole("region", { name: "Rendimiento" });
  await expect(card.locator(".total")).toHaveText(
    /^(-?\d+,\d{2} %|Apunta lo puesto para ver el rendimiento)$/,
  );
  await expect(card).not.toContainText("Faltan");
  await page.screenshot({ path: screenshot(testInfo, "piso-return"), fullPage: true });
});
