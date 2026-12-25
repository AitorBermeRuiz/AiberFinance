import { afterEach, expect, it, vi } from "vitest";
import { heldService, json } from "./held-service.ts";
import { BEHIND_MS, type Read, reader } from "./service.ts";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const inbox = (count: number) => ({ count, movements: [], same_as: [] });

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

it("an older read ends once the newest is shown, though its own answer never comes", async () => {
  const calls = heldService();
  const read = reader("/api/inbox", "No se ha podido leer la Bandeja.", () => {});
  const older = read();
  void read();
  calls[1]?.answer(json(inbox(0)));
  await older;
});

it("an older read ends only once the newest is shown", async () => {
  const calls = heldService();
  const shown: unknown[] = [];
  const read = reader("/api/inbox", "No se ha podido leer la Bandeja.", (r) => shown.push(r));
  let ended = false;
  const older = read().then(() => {
    ended = true;
  });
  const newer = read();

  calls[0]?.answer(json(inbox(1)));
  await new Promise((resolve) => setTimeout(resolve));
  expect(ended).toBe(false);

  calls[1]?.answer(json(inbox(0)));
  await Promise.all([older, newer]);
  expect(shown).toEqual([{ state: "read", data: inbox(0) }]);
});

it("says the failure of a read that keeps what is shown when it replaces one that does not", async () => {
  const calls = heldService();
  const shown: Read<unknown>[] = [];
  const why = "No se ha podido leer la Bandeja.";
  const read = reader("/api/inbox", why, (r) => shown.push(r));
  const first = read();
  calls[0]?.answer(json(inbox(1)));
  await first;

  const afterChange = read();
  void read({ keepShown: true });
  calls[2]?.answer(json({}, false));
  calls[1]?.answer(json(inbox(0)));
  await afterChange;

  expect(shown.at(-1)).toEqual({ state: "failed", why });
});

it("tries again by itself after saying the failure of a read that keeps what is shown", async () => {
  vi.useFakeTimers();
  const calls = heldService();
  const shown: Read<unknown>[] = [];
  const why = "No se ha podido leer la Bandeja.";
  const read = reader("/api/inbox", why, (r) => shown.push(r));
  const first = read();
  calls[0]?.answer(json(inbox(1)));
  await first;

  void read();
  const onReturn = read({ keepShown: true });
  calls[2]?.answer({ ...json({}, false), status: 500 });
  await onReturn;
  expect(shown.at(-1)).toEqual({ state: "failed", why });

  await vi.advanceTimersByTimeAsync(BEHIND_MS);
  calls[3]?.answer(json(inbox(0)));
  await vi.advanceTimersByTimeAsync(0);
  expect(shown.at(-1)).toEqual({ state: "read", data: inbox(0) });
});
