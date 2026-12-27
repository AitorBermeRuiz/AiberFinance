import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Personal = components["schemas"]["Budget"]["personal"];

/** How the month goes against its budget, in a sentence; null when no category has a cap. Only
 * what has gone out already puts it over. */
export function budgetSentence({
  spent_cents: spent,
  budget_cents: budget,
  expected_cents: expected,
}: Pick<Personal, "spent_cents" | "budget_cents" | "expected_cents">): {
  text: string;
  over: boolean;
} | null {
  if (budget === 0) return null;
  if (spent > budget)
    return { text: `Te has pasado ${formatCents(spent - budget)} de tu presupuesto`, over: true };
  const left = budget - spent - expected;
  if (left < 0)
    return { text: `Si llega lo esperado, te pasas ${formatCents(-left)}`, over: false };
  const counting = expected > 0 ? `, contando ${formatCents(expected)} aún por salir` : "";
  return {
    text:
      left === 0
        ? `Has llegado justo a tu presupuesto${counting}`
        : `Te quedan ${formatCents(left)} de tu presupuesto${counting}`,
    over: false,
  };
}
