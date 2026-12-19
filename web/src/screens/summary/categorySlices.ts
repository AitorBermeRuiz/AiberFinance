import { SERIES } from "./charts.tsx";

/** A ring's slices: the four largest positive amounts, in that order and in the first four
 * colours, then the rest added up in the last one. A colour says a line's place this month,
 * never which category it is. */
export function categorySlices(lines: { name: string; cents: number }[]) {
  const positive = lines.filter((l) => l.cents > 0).sort((a, b) => b.cents - a.cents);
  const own = SERIES.length - 1;
  const rest = positive.slice(own);
  return [
    ...positive.slice(0, own).map((l, i) => ({ ...l, colour: SERIES[i] ?? "" })),
    // One line left keeps its name; more are added up into one slice.
    ...(rest.length > 0
      ? [
          {
            name: rest.length > 1 ? `Otras ${rest.length}` : (rest[0]?.name ?? ""),
            cents: rest.reduce((sum, l) => sum + l.cents, 0),
            colour: SERIES[own] ?? "",
          },
        ]
      : []),
  ];
}
