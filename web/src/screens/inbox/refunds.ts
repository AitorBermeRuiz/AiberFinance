import type { components } from "../../api/schema.ts";

type Movement = components["schemas"]["Movement"];
type Split = Movement["splits"][number];

/** Whether money in pays back some expense, which may be the wrong one. */
export const isRefund = (movement: Movement) =>
  movement.splits.some((split) => split.refund_of !== null);

/** Whether a split pays back an expense category, no one expense being known. */
export const paysBackCategory = (split: Split) =>
  split.kind === "refund" && split.refund_of === null;

/** What a split counts as: its category, "Reembolso" of an expense or "Reembolso de Ocio". */
export const splitName = (split: Split) =>
  paysBackCategory(split) ? `Reembolso de ${split.category}` : (split.category ?? "Reembolso");
