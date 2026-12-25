import { expect, test } from "vitest";
import { typedCents } from "../../format/cents.ts";
import { signedCents } from "./euros.ts";

test("an amount is typed again as it was read, with its minus", () => {
  expect(typedCents(123456)).toBe("1234,56");
  expect(typedCents(-5037)).toBe("-50,37");
  expect(signedCents(typedCents(-5037))).toBe(-5037);
});

test("what is not an amount is no cents", () => {
  expect(signedCents("-")).toBeNull();
  expect(signedCents("abc")).toBeNull();
  expect(signedCents("1.234,56")).toBe(123456);
});
