import { expect, test } from "vitest";
import design from "../../../DESIGN.md?raw";

// The design system is DESIGN.md, its values are tokens.css, and every other stylesheet takes them
// from there. A line that cannot says why in a comment on it: /* raw: … */.

const styles: Record<string, string> = import.meta.glob("../**/*.css", {
  query: "?raw",
  import: "default",
  eager: true,
});
const TOKENS = "./tokens.css";
// Their values on a desktop: the narrower windows' come after the first @media.
const [desktop = ""] = withoutComments(styles[TOKENS] ?? "").split("@media");
const tokens = new Map(
  [...desktop.matchAll(/(--[\w-]+):\s*([^;]+);/g)].map(([, name, value]) => [name, value]),
);
const lines = Object.entries(styles)
  .filter(([path]) => path !== TOKENS)
  .flatMap(([path, css]) =>
    css
      .split("\n")
      .map((text, i) => ({ text, where: `${path}:${i + 1} ${text.trim()}` }))
      .filter(({ text }) => !text.includes("/* raw: ")),
  );
const matching = (wrong: RegExp) =>
  lines.filter(({ text }) => wrong.test(text)).map((l) => l.where);

function withoutComments(css: string): string {
  return css.replace(/\/\*[\s\S]*?\*\//g, "");
}

test("a colour is a token", () => {
  expect(lines.length).toBeGreaterThan(1000); // the stylesheets were read
  expect(matching(/#[\da-f]{3,8}\b|\b(rgb|hsl|oklch)a?\(/i)).toEqual([]);
});

test("a type size, a weight, a radius, a space and a shadow are tokens", () => {
  expect(
    matching(
      /^\s*(font-size|border-radius|(row-|column-)?gap|(margin|padding)[\w-]*):.*\d(px|r?em)\b/,
    ),
  ).toEqual([]);
  expect(matching(/^\s*(font-weight:\s*\d|box-shadow:(?!\s*(var|none)))/)).toEqual([]);
});

test("the layout changes only at the two breakpoints", () => {
  expect(matching(/@media.*width(?!: (780|1180)px\) \{)/)).toEqual([]);
});

test("every token used exists", () => {
  const unknown = lines.filter(({ text }) =>
    [...text.matchAll(/var\((--[\w-]+)/g)].some(([, name]) => !tokens.has(name)),
  );
  expect(unknown.map((l) => l.where)).toEqual([]);
});

test("DESIGN.md gives every token with its value", () => {
  const missing = [...tokens].filter(
    ([name, value]) => !design.includes(`| \`${name}\` | \`${value}\` |`),
  );
  expect(missing).toEqual([]);
});
