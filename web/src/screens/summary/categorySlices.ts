import { SERIES } from "./charts.tsx";

/** The ring's slices of the month's spending: the four categories with the most spending, in
 * that order and in the first four colours, then the rest added up in the last one. A colour
 * says a category's place this month, never which category it is. */
export function categorySlices(categories: { category: string; spent_cents: number }[]) {
  const spent = categories
    .filter((c) => c.spent_cents > 0)
    .sort((a, b) => b.spent_cents - a.spent_cents);
  const own = SERIES.length - 1;
  const rest = spent.slice(own);
  return [
    ...spent.slice(0, own).map((c, i) => ({
      name: c.category,
      cents: c.spent_cents,
      colour: SERIES[i] ?? "",
    })),
    // One category left keeps its name; more are added up into one slice.
    ...(rest.length > 0
      ? [
          {
            name: rest.length > 1 ? `Otras ${rest.length}` : (rest[0]?.category ?? ""),
            cents: rest.reduce((sum, c) => sum + c.spent_cents, 0),
            colour: SERIES[own] ?? "",
          },
        ]
      : []),
  ];
}
