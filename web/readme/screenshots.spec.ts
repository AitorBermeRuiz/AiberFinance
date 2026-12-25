import { join } from "node:path";
import type { Browser, Page } from "@playwright/test";
import { expect, test } from "../e2e/test.ts";

const assets = join(import.meta.dirname, "../../docs/assets");

/** Saves what the page shows with rounded corners, transparent outside them, so it sits on
 * GitHub's light and dark pages alike. */
async function save(page: Page, browser: Browser, name: string, radius: number) {
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
  await expect(page.locator(".nav-count")).toBeVisible(); // read apart from the screen
  const shot = (await page.screenshot()).toString("base64");
  const size = page.viewportSize() ?? { width: 0, height: 0 };
  const frame = await browser.newPage({ viewport: size, deviceScaleFactor: 2 });
  await frame.setContent(
    `<style>body{margin:0}img{display:block;width:100vw;height:100vh;border-radius:${radius}px}</style><img src="data:image/png;base64,${shot}">`,
  );
  await frame.screenshot({ path: join(assets, `${name}.png`), omitBackground: true });
  await frame.close();
}

const open = (page: Page, screen: string) =>
  page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: new RegExp(`^${screen}( \\d+)?$`) })
    .click();

// The README names no bank on its images: the demo's accounts and cards take plain names. The
// demo has no salary, so two years of a made-up one keep its income above its expenses.
test.beforeEach(async ({ request }) => {
  const names: Record<string, string> = {
    Openbank: "Cuenta principal",
    CaixaBank: "Segunda cuenta",
    "Tarjeta CaixaBank": "Tarjeta de la segunda cuenta",
  };
  const { accounts } = await (await request.get("/api/accounts")).json();
  for (const account of accounts) {
    for (const [path, { id, name }] of [
      ["accounts", account],
      ...account.cards.map((card: { id: number; name: string }) => ["cards", card]),
    ]) {
      if (!names[name]) continue;
      const answer = await request.patch(`/api/${path}/${id}`, { data: { name: names[name] } });
      expect(answer.ok()).toBe(true);
    }
  }
  for (const year of [2025, 2026]) {
    for (let month = 1; month <= 12; month++) {
      const answer = await request.post("/api/movements", {
        data: {
          account: "Segunda cuenta",
          amount_cents: 185_000,
          date: `${year}-${String(month).padStart(2, "0")}-01`,
          memo: "Nómina",
          category: "Nómina",
        },
      });
      expect(answer.ok()).toBe(true);
    }
  }
});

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
