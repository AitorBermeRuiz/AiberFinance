// Shows each screen in the states nobody opens by hand: loading, empty and failed. It changes what
// the browser receives, never the service.
//   node states.mjs --screen movimientos [--size iphone] [--state loading]
// Pictures: web/screenshots/states/<screen>-<size>.png, the states side by side.
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { openApp, options, screens, sheet, shots, slug, stop, withBrowser } from "./lib.mjs";

const emptied = (value) =>
  Array.isArray(value)
    ? []
    : value !== null && typeof value === "object"
      ? Object.fromEntries(Object.entries(value).map(([key, inner]) => [key, emptied(inner)]))
      : typeof value === "number"
        ? 0
        : value;

const states = {
  loading: () => new Promise(() => {}),
  empty: async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: emptied(await response.json()) });
  },
  failed: (route) => route.fulfill({ status: 500, json: { detail: "made to fail" } }),
};

const { screen, sizes, state } = options({ state: { type: "string" } });
if (state && !states[state]) stop(`--state is one of ${Object.keys(states).join(", ")}`);
const folder = join(shots, "states");
await mkdir(folder, { recursive: true });

await withBrowser(async (browser) => {
  for (const size of sizes) {
    const names = await (async () => {
      const page = await browser.page(size);
      await openApp(page);
      const found = (await screens(page, screen)).map((one) => one.name);
      await page.close();
      return found;
    })();
    for (const name of names) {
      const pictures = [];
      for (const [label, answer] of Object.entries(states)) {
        if (state && state !== label) continue;
        const page = await browser.page(size);
        page.on("pageerror", (error) => console.log(`${name}, ${size}, ${label}: ${error.message}`));
        // Before the app opens: it keeps what it once read, and its first screen reads on arrival.
        await page.route(/^[^/]+\/\/[^/]+\/api\//, (route) => (route.request().method() === "GET" ? answer(route) : route.abort()));
        await page.goto("/");
        const [{ open }] = await screens(page, name);
        await open();
        if (label !== "loading") await page.waitForLoadState("networkidle");
        await page.waitForTimeout(1200); // a state that comes late, such as a placeholder, has arrived
        const path = join(folder, `${slug(name)}-${label}-${size}.png`);
        await page.screenshot({ path, fullPage: true });
        pictures.push({ path, label: `${name}, ${size}: ${label}` });
        await page.close();
      }
      console.log(await sheet(browser, pictures, join(folder, `${slug(name)}-${size}.png`)));
    }
  }
});
