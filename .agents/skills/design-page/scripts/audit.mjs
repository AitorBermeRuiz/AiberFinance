// How far each screen is from DESIGN.md, in what can be measured.
//   node audit.mjs                      every screen at every size (make verify-up first)
//   node audit.mjs --screen bandeja --size iphone
//   node audit.mjs --file page.html     a board or an example instead of the app
//   node audit.mjs --save before        keeps the findings under that name
//   node audit.mjs --against before     says what is gone and what is new since
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileUrl, openApp, options, screens, settled, shots, stop, withBrowser } from "./lib.mjs";
import { inspect } from "./rules.mjs";

const { screen, sizes, file, save, against } = options({
  file: { type: "string" },
  save: { type: "string" },
  against: { type: "string" },
});

const findings = await withBrowser(async (browser) => {
  const found = [];
  for (const size of sizes) {
    const page = await browser.page(size);
    const add = async (name) => {
      for (const finding of await inspect(page)) found.push({ ...finding, screen: name, size });
    };
    if (file) {
      await page.goto(fileUrl(file));
      await add(file);
    } else {
      await openApp(page);
      for (const { name, open } of await screens(page, screen)) {
        await open();
        await settled(page);
        await add(name);
      }
    }
    await page.close();
  }
  return found;
});

// One line per rule and detail, with the screens and sizes that show it.
const lines = new Map();
for (const { rule, detail, screen: name, size } of findings) {
  const key = `${rule}\t${detail}`;
  const where = lines.get(key) ?? new Map();
  where.set(name, [...(where.get(name) ?? []), size]);
  lines.set(key, where);
}
let last = "";
// What the navigation breaks is one finding of the app, whatever screen is measured.
const ofTheApp = (key) => /^(navigation-in-view|one-icon-one-meaning)/.test(key);
for (const [key, where] of [...lines].sort(([a], [b]) => ofTheApp(a) - ofTheApp(b) || a.localeCompare(b))) {
  const [rule, detail] = key.split("\t");
  if (rule !== last) console.log(`\n${rule}${ofTheApp(key) ? " (the navigation: the same on every screen)" : ""}`);
  last = rule;
  const places = [...where].map(([name, at]) => (at.length === sizes.length ? name : `${name} (${at.join(", ")})`));
  console.log(`  ${detail} — ${places.length > 6 ? `${places.length} screens` : places.join("; ")}`);
}
console.log(`\n${findings.length} findings of ${new Set(findings.map((f) => f.rule)).size} rules`);

const kept = (name) => join(shots, "audit", `${name}.json`);
if (save) {
  await mkdir(join(shots, "audit"), { recursive: true });
  await writeFile(kept(save), JSON.stringify(findings));
}
if (against) {
  const before = JSON.parse(await readFile(kept(against), "utf8").catch(() => stop(`Nothing saved as «${against}»`)));
  const measured = new Set(findings.map((f) => f.screen).concat(screen ? [] : before.map((f) => f.screen)));
  const count = (list) => {
    const counts = {};
    for (const f of list)
      if (measured.has(f.screen) && sizes.includes(f.size)) counts[f.rule] = (counts[f.rule] ?? 0) + 1;
    return counts;
  };
  const [was, is] = [count(before), count(findings)];
  console.log(`\nAgainst «${against}»:`);
  for (const rule of new Set([...Object.keys(was), ...Object.keys(is)]))
    console.log(`  ${rule}: ${was[rule] ?? 0} → ${is[rule] ?? 0}`);
}
