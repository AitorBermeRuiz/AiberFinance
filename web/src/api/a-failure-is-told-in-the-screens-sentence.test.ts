import { afterEach, expect, it, vi } from "vitest";
import { heldService, json, notJson } from "./held-service.ts";
import { type Read, reader, write } from "./service.ts";

afterEach(() => vi.unstubAllGlobals());

it.each([
  ["cannot be reached", null],
  ["refuses", json({ detail: "Internal Server Error" }, false)],
  ["answers something that is not JSON", notJson],
])("fails a read with the screen's sentence when the service %s", async (_, answer) => {
  const calls = heldService();
  const shown: Read<unknown>[] = [];
  const reading = reader("/api/budget", "No se ha podido leer el Presupuesto.", (r) =>
    shown.push(r),
  )();
  calls[0]?.answer(answer);
  await reading;

  expect(shown).toEqual([{ state: "failed", why: "No se ha podido leer el Presupuesto." }]);
});

it("says why the service refused a change, in the service's words", async () => {
  const calls = heldService();
  const sent = write("POST", "/api/changes/3/undo", "No se ha podido deshacer.");
  calls[0]?.answer(json({ detail: "Ese cambio ya está deshecho." }, false));

  expect(await sent).toEqual({ refused: "Ese cambio ya está deshecho." });
});

it.each([
  ["cannot be reached", null],
  ["answers something that is not JSON", notJson],
  // FastAPI's own validation answers a list of technical objects, not a sentence.
  [
    "refuses without a sentence",
    json({ detail: [{ msg: "Input should be a valid integer" }] }, false),
  ],
])("refuses a change with the screen's sentence when the service %s", async (_, answer) => {
  const calls = heldService();
  const sent = write("POST", "/api/movements/7/confirm", "No se ha podido confirmar.");
  calls[0]?.answer(answer);

  expect(await sent).toEqual({ refused: "No se ha podido confirmar." });
});
