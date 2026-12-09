import type { components } from "./schema.ts";

type Change = components["schemas"]["Change"];

/** Posts an operation that changes something: the change it made, or the Spanish
 * sentence that says why not (fallback when the service cannot be reached). */
export async function postChange(
  path: string,
  fallback: string,
): Promise<{ change: Change } | { refused: string }> {
  // null when the service cannot be reached or does not answer JSON.
  const response = await fetch(path, { method: "POST" }).catch(() => null);
  const body = await response?.json().catch(() => null);
  return response?.ok ? { change: body as Change } : { refused: body?.detail ?? fallback };
}
