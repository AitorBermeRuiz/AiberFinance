import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type MonthTotals = components["schemas"]["MonthTotals"];

/** The month's expenses and income, which count what is pending as proposed. */
export function MonthTotals({ totals }: { totals: MonthTotals }) {
  return (
    <section className="card">
      <div className="panel-header">
        <h2>Este mes</h2>
        <small className="muted">Con lo pendiente como propuesto</small>
      </div>
      <dl aria-label="Este mes, con lo pendiente como propuesto">
        <div className="row">
          <dt>Gastos del mes</dt>
          <dd>{formatCents(totals.expenses_cents)}</dd>
        </div>
        <div className="row">
          <dt>Ingresos del mes</dt>
          <dd>{formatCents(totals.income_cents)}</dd>
        </div>
      </dl>
    </section>
  );
}
