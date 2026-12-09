import { afterEach, expect, it, vi } from "vitest";
import { type Read, reader, write } from "./service.ts";

type Answer = { ok: boolean; json: () => Promise<unknown> };
const json = (body: unknown, ok = true): Answer => ({ ok, json: async () => body });
const notJson: Answer = { ok: true, json: () => Promise.reject(new SyntaxError("not JSON")) };

/** Stubs fetch: every call waits until the test answers it, in the order the test chooses. */
function heldService() {
  const calls: { url: string; init?: RequestInit; answer: (answer: Answer | null) => void }[] = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    return new Promise<Answer>((resolve, reject) => {
      // null: the service cannot be reached, which fetch reports by rejecting.
      const answer = (given: Answer | null) =>
        given ? resolve(given) : reject(new TypeError("Failed to fetch"));
      calls.push({ url, init, answer });
    });
  });
  return calls;
}

afterEach(() => vi.unstubAllGlobals());

const inbox = (count: number) => ({ count, movements: [] });

it("shows the newest read's answer when an older one arrives late", async () => {
  const calls = heldService();
  const shown: Read<unknown>[] = [];
  const read = reader("/api/inbox", "No se ha podido leer la Bandeja.", (r) => shown.push(r));

  const older = read();
  const newer = read();
  calls[1]?.answer(json(inbox(0)));
  await newer;
  calls[0]?.answer(json(inbox(1)));
  await older;

  expect(shown).toEqual([{ state: "read", data: inbox(0) }]);
});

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

it("sends nothing for a change asked while another is on its way", async () => {
  const calls = heldService();
  const first = write("POST", "/api/movements/7/confirm", "No se ha podido confirmar.");
  const second = write("POST", "/api/movements/7/confirm", "No se ha podido confirmar.");

  expect(await second).toBeNull();
  expect(calls).toHaveLength(1);

  const change = { change_id: 3, summary: "Confirmado." };
  calls[0]?.answer(json(change));
  expect(await first).toEqual({ made: change });

  // Once answered, the next change goes out.
  const third = write("POST", "/api/changes/3/undo", "No se ha podido deshacer.");
  expect(calls).toHaveLength(2);
  calls[1]?.answer(null);
  await third;
});

it("sends a change's body as JSON", async () => {
  const calls = heldService();
  const sent = write("PUT", "/api/movements/7/splits", "No se ha podido cambiar la categoría.", {
    category: "Ocio",
    note: "",
  });
  calls[0]?.answer(json({ change_id: 4, summary: "Confirmado en Ocio." }));
  await sent;

  expect(calls[0]?.url).toBe("/api/movements/7/splits");
  expect(calls[0]?.init).toEqual({
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: '{"category":"Ocio","note":""}',
  });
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
