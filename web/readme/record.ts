import { spawnSync } from "node:child_process";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import type { Locator, Page } from "@playwright/test";
import { assets } from "./demo.ts";

const FPS = 10;
export const pause = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

export const hasFfmpeg = spawnSync("ffmpeg", ["-version"]).status === 0;

/** Draws a dot where the pointer is, in every page opened from now on: a screenshot has no
 * cursor. */
export async function showPointer(page: Page) {
  await page.addInitScript(() => {
    addEventListener("DOMContentLoaded", () => {
      const dot = document.createElement("div");
      dot.style.cssText =
        "position:fixed;z-index:9999;width:26px;height:26px;margin:-13px;border-radius:50%;" +
        "background:#fff6;border:2px solid #fffc;pointer-events:none;left:-50px;top:-50px;" +
        "transition:scale .1s";
      document.body.append(dot);
      const follow = (event: PointerEvent) => {
        dot.style.left = `${event.clientX}px`;
        dot.style.top = `${event.clientY}px`;
        dot.style.scale = event.buttons ? "0.7" : "1";
      };
      for (const type of ["pointermove", "pointerdown", "pointerup"] as const)
        addEventListener(type, follow, true);
    });
  });
}

/** Moves to the middle of it at a speed the eye follows, and presses. */
export async function press(page: Page, target: Locator) {
  await glideTo(page, target);
  await page.mouse.down();
  await pause(120);
  await page.mouse.up();
}

/** Moves to it, scrolling there first when it is out of sight. */
export async function glideTo(page: Page, target: Locator) {
  const shown = await target.evaluate((element) => {
    const { top, bottom } = element.getBoundingClientRect();
    return top >= 0 && bottom <= innerHeight;
  });
  if (!shown) await scrollTo(target, "center");
  const box = await target.boundingBox();
  if (!box) throw new Error("nothing to press");
  await page.mouse.move(box.x + Math.min(box.width / 2, 120), box.y + box.height / 2, {
    steps: 12,
  });
  await pause(350);
}

/** Scrolls as the eye follows, and waits until it stops. */
export async function scrollTo(target: Locator, block: "start" | "center") {
  await target.evaluate((element, block) => {
    element.scrollIntoView({ block, behavior: "smooth" });
  }, block);
  let before = Number.NaN;
  for (;;) {
    await pause(200);
    const now = (await target.boundingBox())?.y ?? 0;
    if (now === before) return;
    before = now;
  }
}

/** Saves what the page shows while act runs as docs/assets/<name>.gif, that many pixels wide. */
export async function record(
  page: Page,
  name: string,
  { width, region }: { width: number; region?: Locator },
  act: () => Promise<void>,
) {
  const folder = await mkdtemp(join(tmpdir(), "aiberfinance-gif-"));
  const clip = (await region?.boundingBox()) ?? undefined;
  const taken: { path: string; at: number }[] = [];
  let acting = true;
  const filming = (async () => {
    while (acting) {
      const path = join(folder, `${taken.length}.png`);
      const at = Date.now();
      await page.screenshot({ path, clip });
      taken.push({ path, at });
    }
  })();
  try {
    await act();
    await pause(700); // so the last frame is taken after all it changed is drawn
  } finally {
    acting = false;
    await filming;
  }
  // Each frame lasts until the next one; the last, long enough to read how it ends.
  const list = taken.map(({ path, at }, i) => {
    const seconds = ((taken[i + 1]?.at ?? at + 2000) - at) / 1000;
    return `file '${path}'\nduration ${seconds}`;
  });
  // Named again, as ffmpeg takes a duration only from a frame that another follows.
  list.push(`file '${taken.at(-1)?.path}'`);
  await writeFile(join(folder, "frames.txt"), list.join("\n"));
  const made = spawnSync("ffmpeg", [
    ...["-loglevel", "error", "-y", "-f", "concat", "-safe", "0"],
    ...["-i", join(folder, "frames.txt"), "-filter_complex"],
    `fps=${FPS},scale=${width}:-1:flags=lanczos,split[a][b];` +
      "[a]palettegen=max_colors=96:stats_mode=diff[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
    join(assets, `${name}.gif`),
  ]);
  await rm(folder, { recursive: true });
  if (made.status !== 0) throw new Error(`ffmpeg: ${made.stderr}`);
}
