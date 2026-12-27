// Proves the audit sees: every rule fires on examples/before.html, none on examples/after.html, and
// each is a rule of DESIGN.md. Run it after changing rules.mjs or an example.
import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { fileUrl, root, skill, withBrowser } from "./lib.mjs";
import { inspect } from "./rules.mjs";

const source = await readFile(join(skill, "scripts/rules.mjs"), "utf8");
const rules = [...new Set([...source.matchAll(/(?:report\(|lacks\(|rule: )"([a-z-]+)"/g)].map(([, rule]) => rule))];
const design = await readFile(join(root, "DESIGN.md"), "utf8");
const problems = rules.filter((rule) => !design.includes(`**\`${rule}\`**`)).map((rule) => `${rule}: not in DESIGN.md`);

await withBrowser(async (browser) => {
  const seen = new Set();
  for (const size of ["mac", "ipad", "iphone"]) {
    const page = await browser.page(size);
    await page.goto(fileUrl(join(skill, "examples/before.html")));
    for (const { rule } of await inspect(page)) seen.add(rule);
    for (const good of ["after.html", "states.html"]) {
      await page.goto(fileUrl(join(skill, "examples", good)));
      for (const { rule, detail } of await inspect(page)) problems.push(`${good}, ${size}: ${rule}: ${detail}`);
    }
    await page.close();
  }
  for (const rule of rules) if (!seen.has(rule)) problems.push(`${rule}: not found in before.html`);
});
console.log(problems.length ? problems.join("\n") : `The audit sees its ${rules.length} rules`);
process.exitCode = problems.length ? 1 : 0;
