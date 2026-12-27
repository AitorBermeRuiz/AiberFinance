// What the skill's scripts share: the browser, the app's screens and the contact sheet.
// Playwright is the web's own, so the skill installs nothing.
import { mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { basename, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";
import { parseArgs } from "node:util";

export const skill = resolve(import.meta.dirname, "..");
export const root = resolve(skill, "../../..");
export const shots = join(root, "web/screenshots");
const { chromium, devices } = createRequire(join(root, "web/package.json"))("@playwright/test");

const phone = devices["iPhone 15"];
const tablet = devices["iPad Pro 11"];
const sizes = {
  mac: { viewport: { width: 1440, height: 900 } },
  ipad: { ...tablet, defaultBrowserType: undefined },
  iphone: { ...phone, defaultBrowserType: undefined },
};
const base = `http://127.0.0.1:${process.env.VERIFY_WEB_PORT ?? "5190"}`;

export const slug = (name) => name.toLowerCase().replaceAll(" ", "-");

/** The command's options: --screen and --size narrow the run, and each script adds its own. */
export function options(own = {}) {
  const { values, positionals } = parseArgs({
    allowPositionals: true,
    options: { screen: { type: "string" }, size: { type: "string" }, ...own },
  });
  if (values.size && !sizes[values.size]) stop(`--size is one of ${Object.keys(sizes).join(", ")}`);
  return { ...values, positionals, sizes: values.size ? [values.size] : Object.keys(sizes) };
}

export function stop(message) {
  console.error(message);
  process.exit(2);
}

/** Runs `work` with a browser that is closed whatever happens. */
export async function withBrowser(work) {
  // Lets the audit read the stylesheets a board links, which are files too.
  const browser = await chromium.launch({ args: ["--allow-file-access-from-files"] });
  try {
    return await work({
      page: async (size) => {
        const context = await browser.newContext({
          ...sizes[size],
          baseURL: base,
          locale: "es-ES",
          timezoneId: "Europe/Madrid",
        });
        return context.newPage();
      },
      plain: () => browser.newPage({ deviceScaleFactor: 1 }),
    });
  } finally {
    await browser.close();
  }
}

export async function openApp(page) {
  await page.goto("/").catch(() => stop(`Nothing answers on ${base}: make verify-up first.`));
  await settled(page);
}

/** Every screen the app's own navigation leads to, so a new one is measured without a list here. It
 * goes there as a wide window does, where every screen is in the side navigation, whatever the
 * phone's bar holds, and shows it at the page's own size. */
export async function screens(page, only) {
  const own = page.viewportSize();
  const wide = async (work) => {
    await page.setViewportSize(sizes.mac.viewport);
    await work();
    await page.setViewportSize(own);
  };
  const nav = page.getByRole("navigation", { name: "Pantallas" });
  const tabs = page.getByRole("group", { name: "Ajustes" }).getByRole("button");
  const names = [];
  const inSettings = [];
  await wide(async () => {
    for (const button of await nav.getByRole("button").all())
      // Its text lies between its icon and its count.
      names.push(
        (await button.getAttribute("aria-label")) ??
          (await button.innerText()).split("\n").find((line) => /\p{L}/u.test(line)),
      );
    await nav.getByRole("button", { name: "Ajustes" }).click();
    await tabs.first().waitFor();
    inSettings.push(...(await tabs.allInnerTexts()).slice(1));
  });
  // Whole, as «Resumen» is part of «Resumen anual».
  const button = (within, name) => within.getByRole("button", { name: new RegExp(`^\\W*${name}\\s*\\d*$`) });
  const found = [
    ...names.map((name) => ({ name, open: () => wide(() => button(nav, name).click()) })),
    ...inSettings.map((name) => ({
      name,
      open: () =>
        wide(async () => {
          await button(nav, "Ajustes").click();
          await button(page.getByRole("group", { name: "Ajustes" }), name).click();
        }),
    })),
  ];
  if (!only) return found;
  const one = found.filter((screen) => slug(screen.name) === slug(only));
  if (one.length === 0) stop(`No screen «${only}»: ${found.map((s) => slug(s.name)).join(", ")}`);
  return one;
}

export async function settled(page) {
  await page.locator("h1").first().waitFor();
  await page.waitForFunction(() => !document.querySelector('[aria-busy="true"]'));
}

/** One picture with several beside each other, each under its label. One that has its size's name
 * gets a line where the first window ends. */
export async function sheet(browser, pictures, out, height = 1100) {
  const cells = await Promise.all(
    pictures.map(async ({ path, label, size }) => {
      const data = (await readFile(path)).toString("base64");
      const { width, height: tall } = sizes[size]?.viewport ?? {};
      const fold = size ? `<hr style="aspect-ratio: ${width} / ${tall}">` : "";
      return `<figure><figcaption>${label ?? basename(path)}</figcaption><div><img src="data:image/png;base64,${data}">${fold}</div></figure>`;
    }),
  );
  const page = await browser.plain();
  await page.setViewportSize({ width: 2400, height });
  await page.setContent(`<style>
    body { margin: 0; display: inline-flex; align-items: start; gap: 12px; padding: 12px; background: #ff00ff; }
    figure { margin: 0; } figcaption { font: 16px system-ui; background: #fff; padding: 4px 8px; }
    div { position: relative; overflow: hidden; width: fit-content; }
    hr { position: absolute; top: 0; left: 0; width: 100%; margin: 0; border: 0; box-sizing: border-box; border-bottom: 3px dashed #ff00ff; }
    img { display: block; max-height: ${height}px; max-width: 1200px; object-fit: contain; object-position: top; }
  </style>${cells.join("")}`);
  await mkdir(resolve(out, ".."), { recursive: true });
  await page.locator("body").screenshot({ path: out });
  await page.close();
  return out;
}

export const fileUrl = (path) => pathToFileURL(resolve(path)).href;
