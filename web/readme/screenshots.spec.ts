import { expect, test } from "../e2e/test.ts";
import { open, plainNamesAndSalary, save } from "./demo.ts";

test.beforeEach(({ request }) => plainNamesAndSalary(request));

test.describe("on the Mac", () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test("the screens the README shows", async ({ page, browser }) => {
    await page.goto("/");
    for (const [screen, name] of [
      ["Resumen", "summary"],
      ["Bandeja", "inbox"],
      ["Presupuesto", "budget"],
    ] as const) {
      await open(page, screen);
      await expect(
        page.getByRole("heading", { level: 1, name: screen, exact: true }),
      ).toBeVisible();
      await save(page, browser, name, 14);
    }
    // The month before the suite's day: the demo's statements reach its end.
    await open(page, "Cuadre");
    await page.getByLabel("Mes").fill("2026-11");
    await page.getByLabel("Mes").blur();
    await expect(
      page.getByRole("region", { name: "Cuenta principal", exact: true }).getByRole("status"),
    ).toHaveText("Cuadrado");
    await save(page, browser, "reconciliation", 14);
  });
});

test.describe("on the iPhone", () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test("the inbox one by one", async ({ page, browser }) => {
    await page.goto("/");
    await open(page, "Bandeja");
    await page.getByRole("button", { name: "Una a una" }).click();
    await save(page, browser, "inbox-phone", 44);
  });
});
