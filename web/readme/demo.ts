import { join } from "node:path";
import type { APIRequestContext, Browser, Page } from "@playwright/test";
import { expect } from "../e2e/test.ts";

// What both sets of images share: the README's (screenshots.spec.ts) and docs/FEATURES.md's
// (features.spec.ts).
export const assets = join(import.meta.dirname, "../../docs/assets");

type Box = { x: number; y: number; width: number; height: number };

/** Saves what the page shows, or that part of it, with rounded corners, transparent outside them,
 * so it sits on GitHub's light and dark pages alike. */
export async function save(page: Page, browser: Browser, name: string, radius: number, clip?: Box) {
  await expect(page.locator('[aria-busy="true"]')).toHaveCount(0);
  await expect(page.locator(".nav-count")).toBeVisible(); // read apart from the screen
  const shot = (await page.screenshot({ clip })).toString("base64");
  const size = clip ?? page.viewportSize() ?? { width: 0, height: 0 };
  const frame = await browser.newPage({
    viewport: { width: Math.ceil(size.width), height: Math.ceil(size.height) },
    deviceScaleFactor: 2,
  });
  await frame.setContent(
    `<style>body{margin:0}img{display:block;width:100vw;height:100vh;border-radius:${radius}px}</style><img src="data:image/png;base64,${shot}">`,
  );
  await frame.screenshot({ path: join(assets, `${name}.png`), omitBackground: true });
  await frame.close();
}

export const open = (page: Page, screen: string) =>
  page
    .getByRole("navigation", { name: "Pantallas" })
    .getByRole("button", { name: new RegExp(`^${screen}( \\d+)?$`) })
    .click();

// The README names no bank on its images: the demo's accounts and cards take plain names. The
// demo has no salary, so two years of a made-up one keep its income above its expenses.
export async function plainNamesAndSalary(request: APIRequestContext) {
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
}
