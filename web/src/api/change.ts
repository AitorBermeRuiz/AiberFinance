import type { components } from "./schema.ts";

type Change = components["schemas"]["Change"];

/** Sends an operation that changes something, a POST or, given a body, a PUT of it as JSON:
 * the change it made, or the Spanish sentence that says why not (fallback when the service
 * cannot be reached). */
export async function sendChange(
  path: string,
  fallback: string,
  put?: object,
): Promise<{ change: Change } | { refused: string }> {
  const request: RequestInit =
    put === undefined
      ? { method: "POST" }
      : {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(put),
        };
  // null when the service cannot be reached or does not answer JSON.
  const response = await fetch(path, request).catch(() => null);
  const body = await response?.json().catch(() => null);
  return response?.ok ? { change: body as Change } : { refused: body?.detail ?? fallback };
}
