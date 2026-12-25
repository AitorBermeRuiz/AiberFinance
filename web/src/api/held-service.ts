import { vi } from "vitest";

// For the tests of service.ts: a stand-in for the service that answers when the test says.

export const json = (body: unknown, ok = true) => Response.json(body, { status: ok ? 200 : 422 });
export const notJson = new Response("not JSON");

/** Stubs fetch: every call waits until the test answers it, in the order the test chooses. */
export function heldService() {
  const calls: { url: string; init?: RequestInit; answer: (answer: Response | null) => void }[] =
    [];
  vi.stubGlobal("fetch", (url: string, init?: RequestInit) => {
    return new Promise<Response>((resolve, reject) => {
      // As fetch does when its signal gives up.
      if (init?.signal?.aborted) reject(init.signal.reason);
      init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
      // null: the service cannot be reached, which fetch reports by rejecting.
      const answer = (given: Response | null) =>
        given ? resolve(given.clone()) : reject(new TypeError("Failed to fetch"));
      calls.push({ url, init, answer });
    });
  });
  return calls;
}
