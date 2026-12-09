import { afterEach, expect, it, vi } from "vitest";
import { heldService, json } from "./held-service.ts";
import { write } from "./service.ts";

afterEach(() => vi.unstubAllGlobals());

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
