import { expect, test } from "vitest";
import { formatDay } from "./day.ts";

test("a day reads day first", () => {
  expect(formatDay("2026-03-01")).toBe("01/03/2026");
});
