import { expect, it } from "vitest";
import { heldService, json } from "./held-service.ts";
import { changedFrom, write } from "./service.ts";

const renamed = { name: "Cuenta B", bank: null };

it("sends what differs from what the form opened with", () => {
  expect(changedFrom({ name: "Cuenta A", bank: null }, renamed)).toEqual({ name: "Cuenta B" });
});

it.each([
  // It may have been saved: typing the old name back must reach the service.
  ["no answer came", null, { name: "Cuenta A" }],
  ["the service refused it", json({ detail: "Ya hay una cuenta con ese nombre." }, false), {}],
])("sends a field put back to what it was only when %s", async (_, answer, sent) => {
  const calls = heldService();
  const opened = { name: "Cuenta A", bank: null };
  const saving = write(
    "PATCH",
    "/api/accounts/1",
    "No se ha podido.",
    changedFrom(opened, renamed),
  );
  calls[0]?.answer(answer);
  await saving;
  expect(changedFrom(opened, { ...opened })).toEqual(sent);
});
