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
