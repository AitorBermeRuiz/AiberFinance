import { expect, test } from "vitest";
import { formatCents } from "../../format/cents.ts";
import { yearlyNote } from "./yearlyNote.ts";

const line = (name: string, cents: number, yearly: boolean) => ({
  date: "2026-05-16",
  name,
  cents,
  refunded_cents: 0,
  yearly,
});

test("a month with a yearly payment says what it includes", () => {
  expect(yearlyNote([line("Préstamo", 23_318, false), line("IBI", 28_763, true)])).toBe(
    `Incluye IBI anual: ${formatCents(28_763)}.`,
  );
});

test("several yearly payments are each named", () => {
  expect(yearlyNote([line("IBI", 28_763, true), line("Seguro", 18_900, true)])).toBe(
    `Incluye IBI anual: ${formatCents(28_763)}; Seguro anual: ${formatCents(18_900)}.`,
  );
});

test("a month without one says nothing", () => {
  expect(yearlyNote([line("Préstamo", 23_318, false)])).toBeNull();
});
