import type { Page } from "@playwright/test";

/** What a reader would trip over in the screen shown, by the limits in DESIGN.md: content past
 * the window's edge or its box, a target under 44px, text under 11px. One line per kind of element,
 * as the screen opens and then with every fold open. */
export async function layoutProblems(page: Page): Promise<string[]> {
  const asItOpens = await problemsShown(page);
  const folds = page.locator("details");
  const wereOpen = await folds.evaluateAll((all) =>
    all.map((fold) => {
      const { open } = fold as HTMLDetailsElement;
      (fold as HTMLDetailsElement).open = true;
      return open;
    }),
  );
  const unfolded = await problemsShown(page);
  // Closed again: the app remembers a fold left open.
  await folds.evaluateAll((all, open) => {
    all.forEach((fold, i) => {
      (fold as HTMLDetailsElement).open = open[i] ?? false;
    });
  }, wereOpen);
  return [...new Set([...asItOpens, ...unfolded])];
}

function problemsShown(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const problems = new Map<string, string>();
    const edge = document.documentElement.clientWidth;
    const report = (problem: string, element: Element, size: string) => {
      const name = `${element.tagName.toLowerCase()}.${element.getAttribute("class") ?? ""}`;
      const text = element.textContent?.trim().slice(0, 30);
      const key = `${problem} ${name}`;
      if (!problems.has(key)) problems.set(key, `${key} «${text}» ${size}`);
    };
    const scrolls = (element: Element | null): boolean =>
      element !== null &&
      (getComputedStyle(element).overflowX !== "visible" || scrolls(element.parentElement));
    for (const element of document.querySelectorAll("body *")) {
      const box = element.getBoundingClientRect();
      if (box.width === 0 || box.height === 0 || !element.checkVisibility()) continue;
      // What scrolls sideways, or is cut on purpose, may be wider than its box.
      if (!scrolls(element.parentElement)) {
        if (box.right > edge + 1) report("past the edge:", element, `${box.right - edge}px`);
        const over = box.right - (element.parentElement?.getBoundingClientRect().right ?? edge);
        const inFlow = getComputedStyle(element).position === "static";
        if (over > 1 && inFlow && element instanceof HTMLElement)
          report("out of its box:", element, `${over}px`);
      }
      if (element.matches("button, select, input, textarea, summary")) {
        // A field inside its label is pressed anywhere on it.
        const { height } = (element.closest("label") ?? element).getBoundingClientRect();
        if (height < 43.5) report("small target:", element, `${height}px high`);
      }
      const hasText = [...element.childNodes].some(
        (node) => node.nodeType === Node.TEXT_NODE && node.textContent?.trim(),
      );
      if (hasText) {
        // A chart's text is drawn at its svg's scale.
        const scale = element instanceof SVGGraphicsElement ? (element.getScreenCTM()?.a ?? 1) : 1;
        const size = Number.parseFloat(getComputedStyle(element).fontSize) * scale;
        if (size < 11) report("small text:", element, `${size.toFixed(1)}px`);
      }
    }
    return [...problems.values()];
  });
}
