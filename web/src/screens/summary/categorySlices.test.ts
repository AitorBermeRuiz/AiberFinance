import { expect, test } from "vitest";
import { categorySlices } from "./categorySlices.ts";
import { SERIES } from "./charts.tsx";

const spent = (category: string, spent_cents: number) => ({ category, spent_cents });

test("the four categories with the most spending take the first four colours, largest first", () => {
  const slices = categorySlices([
    spent("Hogar", 3_000),
    spent("Mascotas", 9_000),
    spent("Libros", 1_000),
    spent("Viajes", 5_000),
  ]);
  expect(slices).toEqual([
    { name: "Mascotas", cents: 9_000, colour: SERIES[0] },
    { name: "Viajes", cents: 5_000, colour: SERIES[1] },
    { name: "Hogar", cents: 3_000, colour: SERIES[2] },
    { name: "Libros", cents: 1_000, colour: SERIES[3] },
  ]);
});

test("a fifth category keeps its name in the colour of the rest", () => {
  const slices = categorySlices([
    spent("A", 500),
    spent("B", 400),
    spent("C", 300),
    spent("D", 200),
    spent("E", 100),
  ]);
  expect(slices.at(-1)).toEqual({ name: "E", cents: 100, colour: SERIES[4] });
});

test("more than one category past the fourth are added up into «Otras N»", () => {
  const slices = categorySlices([
    spent("A", 500),
    spent("B", 400),
    spent("C", 300),
    spent("D", 200),
    spent("E", 100),
    spent("F", 50),
  ]);
  expect(slices).toHaveLength(5);
  expect(slices.at(-1)).toEqual({ name: "Otras 2", cents: 150, colour: SERIES[4] });
});

test("categories with nothing or less than nothing spent are left out", () => {
  expect(categorySlices([spent("A", 0), spent("B", -200), spent("C", 100)])).toEqual([
    { name: "C", cents: 100, colour: SERIES[0] },
  ]);
});

test("a colour follows the category's size, not its name", () => {
  const [first] = categorySlices([spent("Alimentación", 100), spent("Mascotas", 900)]);
  expect(first).toEqual({ name: "Mascotas", cents: 900, colour: SERIES[0] });
});
