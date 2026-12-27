// Shows a movement as still frames: a screenshot sees only its end.
//   node film.mjs --screen bandeja --click "Una a una" [--size iphone] [--hover "Confirmar"]
// It freezes the page's animations as they start and sets each to five moments. Prints what moved,
// how long and with which curve, or that the change is a cut.
// Picture: web/screenshots/film/<screen>-<name>-<size>.png
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { fileUrl, openApp, options, screens, settled, sheet, shots, slug, stop, withBrowser } from "./lib.mjs";

const { screen, sizes, click, hover, file } = options({
  click: { type: "string" },
  hover: { type: "string" },
  file: { type: "string" },
});
const target = click ?? hover;
if (!target || (!screen && !file)) stop("Say --screen (or --file) and what to --click or --hover");
const folder = join(shots, "film");
await mkdir(folder, { recursive: true });

await withBrowser(async (browser) => {
  for (const size of sizes) {
    const page = await browser.page(size);
    if (file) await page.goto(fileUrl(file));
    else {
      await openApp(page);
      const [{ open }] = await screens(page, screen);
      await open();
      await settled(page);
    }
    const control = page
      .getByRole("button", { name: target })
      .or(page.locator("summary", { hasText: target }))
      .or(page.getByRole("link", { name: target }))
      .first();
    if ((await control.count()) === 0) stop(`Nothing to press called «${target}»`);
    await control.scrollIntoViewIfNeeded();
    // The browser's own list, as document.getAnimations() leaves out the inside of a fold.
    const session = await page.context().newCDPSession(page);
    const moving = [];
    session.on("Animation.animationStarted", ({ animation }) => moving.push(animation));
    await session.send("DOM.enable");
    await session.send("Animation.enable");
    await session.send("Animation.setPlaybackRate", { playbackRate: 0.0001 });
    await (click ? control.click() : control.hover());
    await page.waitForTimeout(400);
    if (moving.length === 0) {
      console.log(`${size}: «${target}» changes with a cut: nothing moves`);
      await page.close();
      continue;
    }
    // One that repeats for ever counts as one turn.
    const end = ({ source }) => source.delay + source.duration * (source.iterations || 1);
    await session.send("DOM.getDocument");
    const boxes = [];
    const lines = new Set();
    for (const animation of moving) {
      const { backendNodeId, duration, easing } = animation.source;
      const { node } = await session.send("DOM.describeNode", { backendNodeId });
      const own = node.attributes?.[node.attributes.indexOf("class") + 1];
      const what = `${node.nodeName.toLowerCase()}${node.attributes?.includes("class") ? `.${own.replaceAll(" ", ".")}` : ""}`;
      lines.add(`  ${what} ${animation.name || animation.type} ${Math.round(duration)}ms ${animation.source.keyframesRule?.keyframes[0]?.easing ?? easing}`);
      const box = await session.send("DOM.getBoxModel", { backendNodeId }).catch(() => null);
      if (box) boxes.push(box.model.border);
    }
    console.log(`${size}: «${target}» moves ${moving.length} things\n${[...lines].join("\n")}`);
    // Only what moves, with some of what is around it.
    const { width, height } = page.viewportSize();
    const xs = boxes.flatMap((b) => [b[0], b[4]]);
    const ys = boxes.flatMap((b) => [b[1], b[5]]);
    const x = Math.max(0, Math.min(width, ...xs) - 80);
    const y = Math.max(0, Math.min(height, ...ys) - 80);
    const clip = {
      x,
      y,
      width: Math.min(width, Math.max(...xs, x + 300) + 80) - x,
      height: Math.min(height, Math.max(...ys, y + 200) + 240) - y,
    };
    const longest = Math.max(...moving.map(end));
    const frames = [];
    for (const part of [0, 0.25, 0.5, 0.75, 1]) {
      const at = Math.round(longest * part);
      for (const animation of moving)
        await session.send("Animation.seekAnimations", {
          animations: [animation.id],
          currentTime: Math.min(at, end(animation) - 0.1),
        });
      const path = join(folder, `frame-${frames.length}.png`);
      await page.screenshot({ path, clip, animations: "allow" });
      frames.push({ path, label: `${at}ms` });
    }
    const name = `${slug(screen ?? "file")}-${slug(target)}-${size}`;
    console.log(await sheet(browser, frames, join(folder, `${name}.png`), 800));
    await page.close();
  }
});
