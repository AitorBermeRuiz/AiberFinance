import "./budget.css";
import type { components } from "../../api/schema.ts";
import { type Read, useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";

type Budget = components["schemas"]["Budget"];

const monthName = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });

/** The Month view: what each expense category has spent this month. */
export function BudgetScreen() {
  // No month: the service says which month is this one, on its own clock.
  const [budget] = useRead("/api/budget", "No se ha podido leer el Presupuesto.");

  return (
    <section aria-busy={budget.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Gasto del mes</p>
          <h1>Presupuesto</h1>
          <p className="lede">Gasto neto por categoría, con los reembolsos ya descontados.</p>
        </div>
      </div>
      {/* One panel, as wide as the board's left column. */}
      <div className="splitview">
        <section className="card">
          <div className="panel-header">
            <h2>Categorías</h2>
            <p className="muted" role="status">
              {describe(budget)}
            </p>
          </div>
          {budget.state === "read" && (
            <ul className="rows budget">
              {budget.data.categories.map((row) => (
                <li key={row.category}>
                  <span>{row.category}</span>
                  <span className="amount">{formatCents(row.spent_cents)}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </section>
  );
}

function describe(budget: Read<Budget>): string {
  switch (budget.state) {
    case "reading":
      return "Leyendo…";
    case "failed":
      return budget.why;
    case "read":
      // Noon, so no time zone moves the first of the month into the month before.
      return `Gastado en ${monthName.format(new Date(`${budget.data.month}-01T12:00`))}`;
  }
}
