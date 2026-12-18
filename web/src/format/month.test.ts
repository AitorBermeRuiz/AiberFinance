import { expect, test } from "vitest";
import { spanishMonth } from "./month.ts";

test("a month is written out in Spanish", () => {
  expect(spanishMonth("2026-12")).toBe("diciembre de 2026");
  expect(spanishMonth("2026-01")).toBe("enero de 2026");
});
