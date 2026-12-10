import { vi } from "vitest";

// For the tests of service.ts: a stand-in for the service that answers when the test says.

export type Answer = { ok: boolean; json: () => Promise<unknown> };
export const json = (body: unknown, ok = true): Answer => ({ ok, json: async () => body });
export const notJson: Answer = {
  ok: true,
  json: () => Promise.reject(new SyntaxError("not JSON")),
};

/** Stubs fetch: every call waits until the test answers it, in the order the test chooses. */
export function heldService() {
  const calls: { url: string; init?: RequestInit; answer: (answer: Answer | null) => void }[] = [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    return new Promise<Answer>((resolve, reject) => {
      // As fetch does when its signal gives up.
      init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
      // null: the service cannot be reached, which fetch reports by rejecting.
      const answer = (given: Answer | null) =>
        given ? resolve(given) : reject(new TypeError("Failed to fetch"));
      calls.push({ url, init, answer });
    });
  });
  return calls;
}
