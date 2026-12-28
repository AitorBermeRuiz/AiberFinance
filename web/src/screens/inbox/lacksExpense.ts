import type { components } from "../../api/schema.ts";

type Movement = components["schemas"]["Movement"];

/** Whether money in waits for the owner to say which expense it pays back: nothing told the
 * service, or no expense had room for it. Turned into a transfer, it pays none. */
export const lacksExpense = ({ amount_cents, proposal, transfer }: Movement) =>
  amount_cents > 0 &&
  !transfer &&
  (proposal?.basis === "unknown_expense" || proposal?.basis === "fallback");
