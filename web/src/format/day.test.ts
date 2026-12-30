import { expect, test } from "vitest";
import { formatDay, shortDay } from "./day.ts";

test("a day reads day first", () => {
  expect(formatDay("2026-03-01")).toBe("01/03/2026");
});

test("a short day says its year only beside a day of another year", () => {
  expect(shortDay("2026-12-06")).toBe("6 dic");
  expect(shortDay("2026-12-06", "2026-01-31")).toBe("6 dic");
  expect(shortDay("2025-12-06", "2026-01-31")).toBe("6 dic 2025");
});
