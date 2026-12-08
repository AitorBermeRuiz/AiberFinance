import { describe, expect, it } from "vitest";
import { formatCents } from "./cents.ts";

// Intl puts a no-break space before the euro sign.
const nbsp = String.fromCharCode(0xa0);

describe("formatCents", () => {
  it("shows money out with a minus sign and a decimal comma", () => {
    expect(formatCents(-1240)).toBe(`-12,40${nbsp}€`);
  });

  it("groups thousands with a dot, also with four digits", () => {
    expect(formatCents(123456)).toBe(`1.234,56${nbsp}€`);
    expect(formatCents(-1234567)).toBe(`-12.345,67${nbsp}€`);
  });

  it("always shows two decimals", () => {
    expect(formatCents(5)).toBe(`0,05${nbsp}€`);
    expect(formatCents(1200)).toBe(`12,00${nbsp}€`);
  });
});
