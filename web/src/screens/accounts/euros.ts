import { parseCents } from "../../format/cents.ts";

/** Cents from what was typed, which may start with a minus; null when it is not an amount. */
export function signedCents(text: string): number | null {
  const negative = text.trim().startsWith("-");
  const cents = parseCents(negative ? text.trim().slice(1) : text);
  return cents === null ? null : negative ? -cents : cents;
}
