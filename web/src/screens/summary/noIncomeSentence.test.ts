import { expect, test } from "vitest";
import { noIncomeSentence } from "./noIncomeSentence.ts";

test("a month with no income lines says nothing has come in yet", () => {
  expect(noIncomeSentence(0)).toBe("Aún no hay ingresos este mes.");
});

test("a month whose lines are all at or below zero says nothing came in positive", () => {
  expect(noIncomeSentence(1)).toBe("Este mes no ha entrado nada en positivo.");
});
