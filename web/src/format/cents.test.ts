import { describe, expect, it } from "vitest";
import { formatCents, parseCents, typedCents } from "./cents.ts";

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

describe("typedCents", () => {
  it("shows an amount as it is typed, with its minus", () => {
    expect(typedCents(123456)).toBe("1234,56");
    expect(typedCents(-5037)).toBe("-50,37");
  });
});

describe("parseCents", () => {
  it("reads euros typed with a comma or a dot", () => {
    expect(parseCents("12,40")).toBe(1240);
    expect(parseCents("12.4")).toBe(1240);
    expect(parseCents(" 7 ")).toBe(700);
    expect(parseCents("0,05")).toBe(5);
  });

  it("reads back what formatCents shows, so a field it fills can be edited in place", () => {
    for (const cents of [5, 1240, 123456, 182400, 123456789]) {
      expect(parseCents(formatCents(cents))).toBe(cents);
    }
    expect(parseCents(`12,30${nbsp}€`)).toBe(1230);
  });

  it("refuses what is not an amount of euros", () => {
    for (const typed of ["", "abc", "12,345", "-3", "1.234", "1.23,45", "12.345,6", "€", "1e3"]) {
      expect(parseCents(typed)).toBeNull();
    }
  });
});
