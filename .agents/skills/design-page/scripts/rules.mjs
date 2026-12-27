// What can be measured of DESIGN.md's rules, run inside the page. Each finding names its rule as
// DESIGN.md does. It measures; whether the screen is good is seen in the screenshots.
export function measure() {
  const findings = [];
  const report = (rule, detail) => findings.push({ rule, detail });
  const main = document.querySelector("main") ?? document.body;
  const shown = (element) => {
    const box = element.getBoundingClientRect();
    return box.width > 0 && box.height > 0 && element.checkVisibility({ visibilityProperty: true });
  };
  const all = (selector, within = document) => [...within.querySelectorAll(selector)].filter(shown);
  const words = (element) => element.textContent.trim().replace(/\s+/g, " ");
  const name = (element) => `${element.tagName.toLowerCase()}${[...element.classList].map((c) => `.${c}`).join("")}`;
  const tally = (items) => {
    const counts = new Map();
    for (const item of items) counts.set(item, (counts.get(item) ?? 0) + 1);
    return counts;
  };
  const buttons = all("button, a[href], [role=button]", main);
  const enabled = (element) => !element.matches(":disabled, [aria-disabled=true]");

  // --- Structure
  const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim();
  const probe = document.body.appendChild(document.createElement("i"));
  probe.style.color = accent;
  const accentColour = getComputedStyle(probe).color;
  probe.remove();
  const filled = buttons.filter((b) => getComputedStyle(b).backgroundColor === accentColour);
  if (filled.length > 2) report("one-main-action", `${filled.length} filled buttons in one view`);

  for (const [text, count] of tally(buttons.map(words)))
    if (text && count >= 5) report("row-is-the-target", `«${text}» ${count} times`);

  const crowded = all("li, tr", main)
    .map((row) => buttons.filter((b) => b.closest("li, tr") === row).length)
    .filter((count) => count > 2);
  if (crowded.length > 0)
    report("few-actions-per-row", `${crowded.length} rows with up to ${Math.max(...crowded)} buttons`);

  const amounts = tally(
    all("*", main)
      .filter((e) => e.children.length === 0 && !e.closest("table, svg"))
      .map(words)
      .filter((text) => /^[+-]?[\d.]+,\d\d\s€$/.test(text) && !/^0,00/.test(text))
      .map((text) => text.replace(/^[+-]/, "")),
  );
  for (const [text, count] of amounts) if (count > 2) report("one-fact-once", `${text} ${count} times`);

  const nav = document.querySelector("nav");
  if (nav) {
    const links = [...nav.querySelectorAll("button, a")];
    const cut = links.filter((link) => {
      const box = link.getBoundingClientRect();
      return box.left < -1 || box.right > innerWidth + 1;
    });
    if (cut.length > 0) report("navigation-in-view", `${cut.length} of ${links.length} destinations out of view`);
    const pinned = (e) =>
      e !== null && (["fixed", "sticky"].includes(getComputedStyle(e).position) || pinned(e.parentElement));
    if (!pinned(nav) && document.documentElement.scrollHeight > innerHeight * 1.5)
      report("navigation-in-view", "it scrolls away with the page");
    for (const [path, count] of tally([...nav.querySelectorAll("path")].map((p) => p.getAttribute("d")?.slice(0, 14))))
      if (count > 1) report("one-icon-one-meaning", `${count} destinations share an icon (${path}…)`);
  }

  // --- States and motion: a state counts when some rule with its pseudo-class matches the element.
  const rules = [];
  const walk = (list, parent = "") => {
    for (const rule of list) {
      const selector = rule.selectorText?.replaceAll("&", parent || "&") ?? parent;
      if (rule.selectorText) rules.push({ selector, changes: [...rule.style] });
      if (rule.cssRules) walk(rule.cssRules, selector);
    }
  };
  for (const style of document.styleSheets) {
    try {
      walk(style.cssRules);
    } catch {} // a stylesheet of another origin cannot be read
  }
  const matching = (element, pseudo) =>
    rules.filter(({ selector }) =>
      selector.split(/,(?![^(]*\))/).some((one) => {
        if (!one.includes(pseudo)) return false;
        try {
          return element.matches(one.replaceAll(pseudo, "").trim() || "*");
        } catch {
          return false;
        }
      }),
    );
  const has = (element, pseudo) => matching(element, pseudo).length > 0;
  const pressable = all("button, a[href], [role=button], summary").filter(enabled);
  const missing = (test) => [...new Set(pressable.filter((e) => !test(e)).map(name))];
  const lacks = (rule, what, test) => {
    const without = missing(test);
    if (without.length > 0)
      report(rule, `${what}: ${without.join(", ")}`);
  };
  lacks("every-state", "no :active", (e) => has(e, ":active"));
  lacks("every-state", "no :focus-visible", (e) => has(e, ":focus-visible"));
  if (matchMedia("(hover: hover)").matches) lacks("every-state", "no :hover", (e) => has(e, ":hover"));
  const seconds = (value) => Math.max(...value.split(",").map(Number.parseFloat));
  // A transition counts on something its hover or press changes; a gradient never moves.
  lacks("motion-answers", "changes state with a cut", (e) => {
    const { transitionDuration, transitionProperty } = getComputedStyle(e);
    if (seconds(transitionDuration) === 0) return false;
    const moves = transitionProperty.split(", ");
    const changes = [...matching(e, ":hover"), ...matching(e, ":active")].flatMap((rule) => rule.changes);
    return changes.some((one) => one !== "background-image" && (moves.includes("all") || moves.includes(one)));
  });
  const slow = all("*").filter((e) => seconds(getComputedStyle(e).transitionDuration) > 0.5);
  if (slow.length > 0) report("motion-answers", `over 500ms: ${[...new Set(slow.map(name))].slice(0, 4).join(", ")}`);

  // --- Depth: what floats over the content says so.
  for (const element of all("body *")) {
    const style = getComputedStyle(element);
    const floats = style.position === "fixed" || element.matches("dialog, [popover], [role=dialog], [role=menu]");
    if (floats && style.boxShadow === "none" && style.backdropFilter === "none")
      report("floating-is-lifted", `${name(element)} floats with no shadow or material`);
  }

  // --- Reading
  const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const rgba = (colour) => {
    canvas.clearRect(0, 0, 1, 1);
    canvas.fillStyle = colour;
    canvas.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = canvas.getImageData(0, 0, 1, 1).data;
    return [r, g, b, a / 255];
  };
  const over = ([r, g, b, a], under) => [r, g, b].map((c, i) => c * a + under[i] * (1 - a));
  const behind = (element) => {
    if (!element) return [255, 255, 255];
    const colour = rgba(getComputedStyle(element).backgroundColor);
    return colour[3] === 1 ? colour.slice(0, 3) : over(colour, behind(element.parentElement));
  };
  const light = (colour) => {
    const [r, g, b] = colour.map((c) => {
      const s = c / 255;
      return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
    });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (one, two) => {
    const [high, low] = [light(one), light(two)].sort((a, b) => b - a);
    return (high + 0.05) / (low + 0.05);
  };
  const faint = new Map();
  const read = (element, style, what) => {
    const under = behind(element);
    const found = ratio(over(rgba(style.color), under), under);
    const size = Number.parseFloat(style.fontSize);
    const large = size >= 24 || (size >= 18.66 && Number(style.fontWeight) >= 700);
    if (found < (large ? 3 : 4.5)) faint.set(`${name(element)}${what} ${found.toFixed(1)}:1`, true);
  };
  for (const element of all("body *")) {
    if (element.closest("svg") || element.closest(":disabled, [aria-disabled=true]")) continue;
    if ([...element.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()))
      read(element, getComputedStyle(element), "");
    if (element.placeholder) read(element, getComputedStyle(element, "::placeholder"), "::placeholder");
  }
  for (const one of faint.keys()) report("contrast", one);

  const texts = all("body *").flatMap((e) =>
    [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()),
  );
  const raw = texts.filter((t) => /\b\d{4}-\d{2}(-\d{2})?\b/.test(t));
  if (raw.length > 0) report("plain-words", `${raw.length} dates as the machine writes them, like «${raw[0]}»`);
  const inner = texts.filter((t) => /(^|\s)#\d{2,}\b/.test(t));
  if (inner.length > 0) report("plain-words", `an internal reference: «${inner[0]}»`);
  return findings;
}

/** What still moves for who asked for less motion. Colours and opacity may. */
export function stillMoving() {
  const long = (value) => value.split(",").some((one) => Number.parseFloat(one) > 0.05);
  const moves = /all|transform|translate|scale|rotate|size|height|width|inset|top|left|right|bottom|margin/;
  const found = new Set();
  for (const element of document.querySelectorAll("body *")) {
    for (const part of [null, "::before", "::after", "::details-content"]) {
      const style = getComputedStyle(element, part);
      const slides = moves.test(style.transitionProperty) && long(style.transitionDuration);
      const name = style.animationName;
      const frames = [...document.styleSheets]
        .flatMap((sheet) => [...sheet.cssRules])
        .filter((rule) => rule instanceof CSSKeyframesRule && name.split(", ").includes(rule.name));
      const runs = long(style.animationDuration) && frames.some((rule) => /transform|translate|scale|rotate/.test(rule.cssText));
      if (slides || runs) found.add(`${element.tagName.toLowerCase()}${part ?? ""}`);
    }
  }
  return found.size === 0 ? [] : [{ rule: "motion-is-optional", detail: `still moves: ${[...found].join(", ")}` }];
}

/** Every finding on the page shown. */
export async function inspect(page) {
  const findings = await page.evaluate(measure);
  await page.emulateMedia({ reducedMotion: "reduce" });
  findings.push(...(await page.evaluate(stillMoving)));
  await page.emulateMedia({ reducedMotion: null });
  return findings;
}
