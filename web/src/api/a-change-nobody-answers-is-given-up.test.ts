import { afterEach, expect, it, vi } from "vitest";
import { heldService, json, notJson } from "./held-service.ts";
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

const sentences = { refused: "No se ha podido subir.", unanswered: "No se sabe si se ha subido." };
const upload = () => write("POST", "/api/statements", sentences, { files: [] });

it("waits for an upload longer than for any other change, and then says it does not know", async () => {
  const runOut = patience();
  heldService();
  const sent = upload();
  runOut();

  expect(await sent).toEqual({ refused: sentences.unanswered });
  // The wait is already over for this one: only how long it asked for matters.
  await write("POST", "/api/movements/7/confirm", "No se ha podido confirmar.");
  const [[long = 0] = [], [usual = 0] = []] = vi.mocked(AbortSignal.timeout).mock.calls;
  expect(long).toBeGreaterThan(usual);
});

it.each([
  ["cannot be reached", null, sentences.unanswered],
  ["is cut off by a proxy", { ...notJson, ok: false, status: 504 }, sentences.unanswered],
  ["breaks", { ...notJson, ok: false, status: 500 }, sentences.unanswered],
  ["refuses without a sentence", json({ detail: [] }, false), sentences.refused],
  ["refuses in a sentence", json({ detail: "Súbelo otra vez." }, false), "Súbelo otra vez."],
])("says of an upload what is known when the service %s", async (_, answer, said) => {
  const calls = heldService();
  const sent = upload();
  calls[0]?.answer(answer);

  expect(await sent).toEqual({ refused: said });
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
