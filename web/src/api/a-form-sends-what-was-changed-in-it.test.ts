import { expect, it } from "vitest";
import { changedFrom } from "./service.ts";

it("sends what differs from what the form opened with, and again what it sent before", () => {
  const opened = { name: "Cuenta A", bank: null };
  expect(changedFrom(opened, { name: "Cuenta B", bank: null })).toEqual({ name: "Cuenta B" });
  // No answer came, so the service may hold B: typing A back must reach it.
  expect(changedFrom(opened, { name: "Cuenta A", bank: null })).toEqual({ name: "Cuenta A" });
});
