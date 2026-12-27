// Puts screenshots side by side, to judge a screen at its three sizes in one look.
//   node sheet.mjs bandeja resumen      the last look's pictures (make verify-look), one sheet each
//   node sheet.mjs --keep before        keeps the last look's pictures under that name
//   node sheet.mjs bandeja --against before   what it was above, what it is below, per size
//   node sheet.mjs --changed before     the screens whose pictures differ from those kept
//   node sheet.mjs --file board.html    a board at the three sizes, without the app
// Pictures: web/screenshots/sheets/
import { copyFile, mkdir, readdir, readFile } from "node:fs/promises";
import { basename, join } from "node:path";
import { fileUrl, options, sheet, shots, stop, withBrowser } from "./lib.mjs";

const { positionals, sizes, keep, changed, against, file } = options({
  keep: { type: "string" },
  changed: { type: "string" },
  against: { type: "string" },
  file: { type: "string" },
});
const sheets = join(shots, "sheets");

if (keep) {
  const pictures = (await readdir(shots)).filter((name) => /^verify-.*\.png$/.test(name));
  if (pictures.length === 0) stop("No look to keep: make verify-look first");
  await mkdir(join(shots, keep), { recursive: true });
  for (const name of pictures) await copyFile(join(shots, name), join(shots, keep, name));
  console.log(`${pictures.length} pictures kept as «${keep}»`);
}

if (changed) {
  const was = (await readdir(join(shots, changed)).catch(() => stop(`Nothing kept as «${changed}»`))).filter((name) => name.endsWith(".png"));
  const different = [];
  for (const name of was) {
    const now = await readFile(join(shots, name)).catch(() => null);
    if (!now?.equals(await readFile(join(shots, changed, name)))) different.push(basename(name, ".png").replace("verify-", ""));
  }
  console.log(different.length ? `Changed since «${changed}»: ${different.join(", ")}` : `Nothing changed since «${changed}»`);
}

if (file || positionals.length > 0) await withBrowser(async (browser) => {
  if (file) {
    const pictures = [];
    await mkdir(sheets, { recursive: true });
    for (const size of sizes) {
      const page = await browser.page(size);
      await page.goto(fileUrl(file));
      await page.waitForTimeout(1500); // what comes in late or moving has arrived
      const path = join(sheets, `file-${size}.png`);
      await page.screenshot({ path, fullPage: true });
      pictures.push({ path, label: size, size });
      await page.close();
    }
    console.log(await sheet(browser, pictures, join(sheets, `${basename(file, ".html")}.png`)));
  }
  for (const name of positionals) {
    const now = sizes.map((size) => ({ path: join(shots, `verify-${name}-${size}.png`), label: against ? `${size}, now` : size, size }));
    const was = sizes.map((size) => ({ path: join(shots, against ?? "", `verify-${name}-${size}.png`), label: `${size}, ${against}`, size }));
    const pictures = against ? sizes.flatMap((_, i) => [was[i], now[i]]) : now;
    console.log(await sheet(browser, pictures, join(sheets, `${name}.png`)));
  }
});
