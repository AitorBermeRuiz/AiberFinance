import "./budget.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { spanishMonth } from "../../format/month.ts";
import { CategoryName } from "../categories/CategoryName.tsx";
import { type BarState, barState } from "./barState.ts";

type Budget = components["schemas"]["Budget"];
type Category = Budget["categories"][number];

const stateWords: Record<BarState, string> = {
  normal: "Dentro del tope",
  warning: "Cerca del tope",
  over: "Por encima del tope",
};

/** The Month view: the owner's monthly check. Each personal expense category against its cap,
 * what is still to review, and, opened, its description and its year to date. */
export function BudgetScreen({
  initialMonth,
  onOpenYear,
}: {
  initialMonth: string;
  onOpenYear: () => void;
}) {
  // Empty: the service says which month is this one, on its own clock.
  const [chosen, setChosen] = useState(initialMonth);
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
        <button type="button" onClick={onOpenYear}>
          Ver el año
        </button>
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
                <CategoryRow key={row.category} row={row} sheets={budget.data.sheets} />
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
        <p role="status">
          {budget.sheets
            ? "Totales de Sheets: sin tope ni cuadre"
            : personal.squared
              ? "Cuadrado"
              : "Sin cuadrar: faltan extractos"}
        </p>
      </div>
      <dl className="figures">
        <div>
          <dt>Gastado</dt>
          <dd>{formatCents(personal.spent_cents)}</dd>
        </div>
        {!budget.sheets && <AgainstBudget personal={personal} />}
      </dl>
      {personal.expected_overage_cents !== null && (
        <p role="status">
          Si llega lo esperado, te pasas {formatCents(personal.expected_overage_cents)}.
        </p>
      )}
    </section>
  );
}

function AgainstBudget({ personal }: { personal: Budget["personal"] }) {
  return (
    <>
      <div>
        <dt>Presupuesto</dt>
        <dd>{formatCents(personal.budget_cents)}</dd>
      </div>
      <div>
        <dt>Esperado</dt>
        <dd>{formatCents(personal.expected_cents)}</dd>
      </div>
      <div>
        <dt>Total con lo esperado</dt>
        <dd>{formatCents(personal.total_with_expected_cents)}</dd>
      </div>
      <div>
        <dt>Neto por revisar</dt>
        <dd>{formatCents(personal.net_to_review_cents)}</dd>
      </div>
      {personal.surplus_cents !== null && (
        <div>
          <dt>Excedente</dt>
          <dd>{formatCents(personal.surplus_cents)}</dd>
        </div>
      )}
    </>
  );
}

function CategoryRow({ row, sheets }: { row: Category; sheets: boolean }) {
  const cap = row.cap_cents;
  const state = cap === null ? null : barState(row.spent_cents, cap);
  // The bar's end is the cap: the dotted stretch starts where spent ends and the track clips it.
  const scale = Math.max(cap ?? 1, 1);
  const barLabel = (state: BarState) =>
    `${row.category}: ${stateWords[state]}${row.expected_passes_cap ? ", con lo esperado por encima del tope" : ""}`;
  return (
    <li>
      <details>
        <summary>
          <span className="name">
            <CategoryName name={row.category} />
          </span>
          <span className="amount" data-state={state ?? undefined}>
            {formatCents(row.spent_cents)}
            {cap !== null && <span className="muted"> de {formatCents(cap)}</span>}
            {row.expected_cents > 0 && (
              <span className="muted"> · {formatCents(row.expected_cents)} esperado</span>
            )}
          </span>
          {state !== null && cap !== null && (
            <span className="track">
              <progress
                className="bar"
                data-state={state}
                max={scale}
                value={row.spent_cents}
                aria-label={barLabel(state)}
              />
              {row.expected_cents > 0 && (
                <span
                  className="expected-stretch"
                  data-testid="expected-stretch"
                  style={{
                    left: `${(Math.max(row.spent_cents, 0) / scale) * 100}%`,
                    width: `${(row.expected_cents / scale) * 100}%`,
                  }}
                />
              )}
            </span>
          )}
          {cap === null && row.expected_cents > 0 && (
            <span
              className="track"
              role="img"
              aria-label={`${row.category}: sin tope, ${formatCents(row.expected_cents)} esperado`}
            >
              <span className="expected-stretch" data-testid="expected-stretch" />
            </span>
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
          En el año: {formatCents(row.year_to_date_spent_cents)}
          {!sheets && ` de ${formatCents(row.year_to_date_cap_cents)}`}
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
      return `Gastado en ${spanishMonth(budget.data.month)}`;
  }
}
