export type BarState = "normal" | "warning" | "over";

/** How a category's bar reads against its cap: warning from 80 %, over above 100 %. Whole cents
 * compared crosswise, never a division, so 80 % is exactly 80 %. */
export function barState(spentCents: number, capCents: number): BarState {
  if (spentCents <= 0) return "normal"; // nothing spent, or refunds left it below zero
  if (spentCents > capCents) return "over";
  if (spentCents * 100 >= capCents * 80) return "warning";
  return "normal";
}
