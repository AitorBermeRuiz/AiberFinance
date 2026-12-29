import { expect, test } from "vitest";
import { nearestFirst } from "./nearestFirst.ts";

const dated = (...dates: string[]) => dates.map((date, id) => ({ id, date }));

test("what is nearest to the day goes first, before or after it, across months and years", () => {
  const expenses = dated("2027-01-20", "2026-12-28", "2026-12-01", "2025-12-31");
  expect(nearestFirst(expenses, "2026-12-31").map((e) => e.date)).toEqual([
    "2026-12-28",
    "2027-01-20",
    "2026-12-01",
    "2025-12-31",
  ]);
});

test("what is as many days away keeps its order", () => {
  const expenses = dated("2026-12-12", "2026-12-08", "2026-12-08");
  expect(nearestFirst(expenses, "2026-12-10").map((e) => e.id)).toEqual([0, 1, 2]);
});
