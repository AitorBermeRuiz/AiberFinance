import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type MonthTotals = components["schemas"]["MonthTotals"];

/** The month's expenses and income, which count what is pending as proposed. */
export function MonthTotals({ totals }: { totals: MonthTotals }) {
  return (
    <dl className="totals" aria-label="Este mes, con lo pendiente como propuesto">
      <div>
        <dt className="muted">Gastos del mes</dt>
        <dd>{formatCents(totals.expenses_cents)}</dd>
      </div>
      <div>
        <dt className="muted">Ingresos del mes</dt>
        <dd>{formatCents(totals.income_cents)}</dd>
      </div>
    </dl>
  );
}
