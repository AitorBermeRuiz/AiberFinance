import "./budget.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { CategoryName } from "../categories/CategoryName.tsx";
import { type BarState, barState } from "./barState.ts";

type Budget = components["schemas"]["Budget"];
type Category = Budget["categories"][number];

const monthName = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const stateWords: Record<BarState, string> = {
  normal: "Dentro del tope",
  warning: "Cerca del tope",
  over: "Por encima del tope",
};

/** The Month view: the owner's monthly check. Each personal expense category against its cap,
 * what is still to review, and, opened, its description and its year to date. */
export function BudgetScreen() {
  // Empty: the service says which month is this one, on its own clock.
  const [chosen, setChosen] = useState("");
  const [budget] = useRead(
    chosen === "" ? "/api/budget" : `/api/budget?month=${chosen}`,
    "No se ha podido leer el Presupuesto.",
  );

  return (
    <section aria-busy={budget.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Gasto del mes</p>
          <h1>Presupuesto</h1>
          <p className="lede">Gasto neto por categoría, con los reembolsos ya descontados.</p>
        </div>
        <label>
          Mes
          <input
            type="month"
            value={chosen === "" && budget.state === "read" ? budget.data.month : chosen}
            onChange={(event) => setChosen(event.currentTarget.value)}
          />
        </label>
      </div>
      {budget.state === "read" && <PersonalBlock budget={budget.data} />}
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
                <CategoryRow key={row.category} row={row} />
              ))}
            </ul>
          )}
        </section>
      </div>
    </section>
  );
}

function PersonalBlock({ budget }: { budget: Budget }) {
  const { personal } = budget;
  return (
    <section className="card personal" aria-label="Personal">
      <div className="panel-header">
        <h2>Personal</h2>
        <p role="status">{personal.squared ? "Cuadrado" : "Sin cuadrar: faltan extractos"}</p>
      </div>
      <dl className="figures">
        <div>
          <dt>Gastado</dt>
          <dd>{formatCents(personal.spent_cents)}</dd>
        </div>
        <div>
          <dt>Presupuesto</dt>
          <dd>{formatCents(personal.budget_cents)}</dd>
        </div>
        <div>
          <dt>Neto por revisar</dt>
          <dd>{formatCents(personal.net_to_review_cents)}</dd>
        </div>
      </dl>
    </section>
  );
}

function CategoryRow({ row }: { row: Category }) {
  const cap = row.cap_cents;
  const state = cap === null ? null : barState(row.spent_cents, cap);
  return (
    <li>
      <details>
        <summary>
          <span className="name">
            <CategoryName name={row.category} />
          </span>
          <span className="amount">
            {formatCents(row.spent_cents)}
            {cap !== null && <span className="muted"> de {formatCents(cap)}</span>}
          </span>
          {state !== null && cap !== null && (
            <progress
              className="bar"
              data-state={state}
              max={Math.max(cap, 1)}
              value={row.spent_cents}
              aria-label={`${row.category}: ${stateWords[state]}`}
            />
          )}
        </summary>
        {row.pending_count > 0 && (
          <p className="muted">
            {formatCents(row.net_to_review_cents)} por revisar en {row.pending_count}{" "}
            {row.pending_count === 1 ? "gasto pendiente" : "gastos pendientes"}
          </p>
        )}
        <p>{row.description}</p>
        <p className="muted">
          En el año: {formatCents(row.year_to_date_spent_cents)} de{" "}
          {formatCents(row.year_to_date_cap_cents)}
        </p>
      </details>
    </li>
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
