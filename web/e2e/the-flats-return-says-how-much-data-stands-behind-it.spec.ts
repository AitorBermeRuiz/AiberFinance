import { screenshot } from "./screenshot.ts";
import { expect, test } from "./test.ts";

// The demo's accounts start in 2026-11 though its flat has years of movements: on NOW only one
// complete month counts, so the card says how many are missing.
test("the return card reads a percentage, the months missing or the capital to write", async ({
  page,
}, testInfo) => {
  await page.goto("/");
  await page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: "Piso" })
    .click();

  const card = page.getByRole("region", { name: "Rendimiento" });
  await expect(card.locator(".total")).toHaveText("Faltan 11 meses");
  await expect(card).toHaveText(
    "RendimientoFaltan 11 mesesResultado de los últimos doce meses completos entre lo puesto",
  );
  await page.screenshot({ path: screenshot(testInfo, "piso-return"), fullPage: true });
});
