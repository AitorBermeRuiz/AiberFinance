import { expect, test } from "vitest";
import { budgetSentence } from "./budgetSentence.ts";

const month = (spent: number, expected = 0, budget = 100_000) => ({
  spent_cents: spent,
  budget_cents: budget,
  expected_cents: expected,
});
// The space before the euro sign is a non-breaking one.
const text = (...args: Parameters<typeof month>) =>
  budgetSentence(month(...args))?.text.replace(/\s/g, " ");

test("what is left takes off what is still to go out, and says so", () => {
  expect(text(60_000)).toBe("Te quedan 400,00 € de tu presupuesto");
  expect(text(60_000, 5_400)).toBe(
    "Te quedan 346,00 € de tu presupuesto, contando 54,00 € aún por salir",
  );
});

test("a month within its budget that will pass it says when", () => {
  expect(text(98_000, 6_700)).toBe("Si llega lo esperado, te pasas 47,00 €");
  expect(budgetSentence(month(98_000, 6_700))?.over).toBe(false);
});

test("a month over its budget says by how much, without what has not gone out", () => {
  expect(text(112_345, 5_000)).toBe("Te has pasado 123,45 € de tu presupuesto");
  expect(budgetSentence(month(112_345))?.over).toBe(true);
});

test("a month that spends its budget to the cent, and one with no budget", () => {
  expect(text(100_000)).toBe("Has llegado justo a tu presupuesto");
  expect(budgetSentence(month(5_000, 0, 0))).toBeNull();
});
