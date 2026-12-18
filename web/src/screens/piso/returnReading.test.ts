import { expect, test } from "vitest";
import { returnReading } from "./returnReading.ts";

const base = {
  months: ["2026-01", "2026-02"],
  months_missing: 0,
  capital_cents: 2341800,
  result_cents: 321456,
  percent: 13.73,
  not_squared: [],
};

test("twelve months and a capital read as a percentage with a comma", () => {
  expect(returnReading(base)).toEqual({ headline: "13,73 %", notSquared: [] });
});

test("missing months say how many, with the singular for one", () => {
  expect(returnReading({ ...base, months_missing: 3, percent: null }).headline).toBe(
    "Faltan 3 meses",
  );
  expect(returnReading({ ...base, months_missing: 1, percent: null }).headline).toBe("Falta 1 mes");
});

test("without capital the screen points to the figure to write", () => {
  expect(returnReading({ ...base, capital_cents: null, percent: null }).headline).toBe(
    "Apunta lo puesto para ver el rendimiento",
  );
});

test("the months not squared are named", () => {
  expect(returnReading({ ...base, not_squared: ["2026-02"] }).notSquared).toEqual(["febrero"]);
});
