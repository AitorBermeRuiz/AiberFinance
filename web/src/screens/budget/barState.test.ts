import { describe, expect, it } from "vitest";
import { barState } from "./barState.ts";

describe("barState", () => {
  it("reads normal at 79 % of the cap", () => {
    expect(barState(7900, 10000)).toBe("normal");
  });

  it("reads warning at 80 % and at the cap itself", () => {
    expect(barState(8000, 10000)).toBe("warning");
    expect(barState(10000, 10000)).toBe("warning");
  });

  it("reads over above the cap", () => {
    expect(barState(10100, 10000)).toBe("over");
  });

  it("reads over when anything is spent against a cap of nothing", () => {
    expect(barState(1, 0)).toBe("over");
  });

  it("reads normal when nothing is spent or refunds left it below zero", () => {
    expect(barState(0, 0)).toBe("normal");
    expect(barState(-500, 0)).toBe("normal");
    expect(barState(-500, 10000)).toBe("normal");
  });
});
