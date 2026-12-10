import { afterEach, expect, it, vi } from "vitest";
import { heldService } from "./held-service.ts";
import { type Read, reader, write } from "./service.ts";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

/** Stands in for the time the module waits for an answer: the test says when it is over. */
function patience() {
  const waited = new AbortController();
  vi.spyOn(AbortSignal, "timeout").mockReturnValue(waited.signal);
  return () => waited.abort(new DOMException("too long", "TimeoutError"));
}

it("refuses a change the service never answers, and the next change goes out", async () => {
  const runOut = patience();
  const calls = heldService();
  const sent = write("POST", "/api/movements/7/confirm", "No se ha podido confirmar.");
  runOut();

  expect(await sent).toEqual({ refused: "No se ha podido confirmar." });

  const next = write("POST", "/api/movements/7/confirm", "No se ha podido confirmar.");
  expect(calls).toHaveLength(2);
  calls[1]?.answer(null);
  await next;
});

it("fails a read the service never answers", async () => {
  const runOut = patience();
  heldService();
  const shown: Read<unknown>[] = [];
  const reading = reader("/api/budget", "No se ha podido leer el Presupuesto.", (r) =>
    shown.push(r),
  )();
  runOut();
  await reading;

  expect(shown).toEqual([{ state: "failed", why: "No se ha podido leer el Presupuesto." }]);
});
