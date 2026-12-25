import { afterEach, expect, it, vi } from "vitest";
import { heldService, json } from "./held-service.ts";
import { type Read, reader } from "./service.ts";

afterEach(() => vi.unstubAllGlobals());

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

it("a fresh read shows its failure, though it replaces one that keeps what is shown", async () => {
  const calls = heldService();
  const shown: Read<unknown>[] = [];
  const why = "No se ha podido leer la Bandeja.";
  const read = reader("/api/inbox", why, (r) => shown.push(r));
  const first = read();
  calls[0]?.answer(json(inbox(1)));
  await first;

  void read({ keepShown: true });
  const fresh = read({ fresh: true });
  calls[2]?.answer(Response.json({}, { status: 500 }));
  await fresh;

  expect(shown.at(-1)).toEqual({ state: "failed", why });
});

it("a read that replaces an unanswered fresh one is fresh too, and the next one is not", async () => {
  const calls = heldService();
  const read = reader("/api/inbox", "No se ha podido leer la Bandeja.", () => {});
  void read({ fresh: true });
  const newer = read();
  calls[1]?.answer(json(inbox(0)));
  await newer;
  void read();

  expect(calls.map(({ init }) => init?.cache)).toEqual(["no-store", "no-store", undefined]);
});
