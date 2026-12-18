import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { monthName } from "../../format/month.ts";
import { Figures, monthLabel, PairBars } from "../summary/charts.tsx";
import { CategoryMonths } from "./CategoryMonths.tsx";

type BudgetYear = components["schemas"]["BudgetYear"];
type Totals = components["schemas"]["Figures"];

export const signed = (cents: number) => (cents > 0 ? "+" : "") + formatCents(cents);

/** The difference with its share of the income, when there is any income. */
export const differenceText = (totals: Totals) =>
  `${signed(totals.difference_cents)}${totals.difference_percent === null ? "" : ` (${totals.difference_percent} % de los ingresos)`}`;

/** One year: its figures over the complete months, the months side by side, the difference
 * adding up, and each category by month against its cap. */
export function OneYear({ year }: { year: BudgetYear }) {
  if (!year.has_data)
    return (
      <p className="card muted" role="status">
        Sin datos en {year.year}.
      </p>
    );
  const inProgress = year.months.some((m) => m.in_progress);
  const { figures, previous_year: previous, most_spent_month: most } = year;
  return (
    <>
      <p className="context muted">
        Con lo pendiente como propuesto
        {inProgress && " · * mes en curso: no entra en las cifras ni en la comparación"}
      </p>
      {figures ? (
        <dl className="card figures" aria-label={`Cifras de ${year.year}`}>
          <div>
            <dt>Ingresos personales</dt>
            <dd>{formatCents(figures.income_cents)}</dd>
          </div>
          <div>
            <dt>Gastos netos</dt>
            <dd>{formatCents(figures.expenses_cents)}</dd>
          </div>
          <div>
            <dt>Diferencia registrada</dt>
            <dd>{differenceText(figures)}</dd>
          </div>
          {most && (
            <div>
              <dt>Mes con más gasto</dt>
              <dd>
                {monthName(most.month)} · {formatCents(most.expenses_cents)}
              </dd>
            </div>
          )}
        </dl>
      ) : (
        <p className="card muted" role="status">
          Aún no hay meses cerrados en {year.year}.
        </p>
      )}
      {figures &&
        (previous ? (
          <p className="muted" role="status">
            Los mismos meses de {previous.year}: gastos {formatCents(previous.expenses_cents)},
            diferencia {differenceText(previous)}.
          </p>
        ) : (
          <p className="muted" role="status">
            Sin datos del año anterior para comparar.
          </p>
        ))}
      <div className="annual-grid">
        <section className="card" aria-labelledby="months-title">
          <div className="chart-heading">
            <p className="eyebrow">El año</p>
            <h2 id="months-title">Ingresos y gastos, mes a mes</h2>
          </div>
          <PairBars
            pairs={year.months.map((m) => ({
              ...m,
              label: monthLabel({ month: m.month, partial: m.in_progress }),
            }))}
            ariaLabel={`Ingresos y gastos de cada mes de ${year.year}`}
            caption={String(year.year)}
            firstColumn="Mes"
            period="mes"
            minSlots={12}
          />
          <div className="chart-foot">
            <span>La diferencia se va sumando mes a mes, sin el mes en curso.</span>
            <Figures
              caption="Diferencia acumulada de los meses cerrados"
              head={["Mes", "Acumulada"]}
              rows={year.months.map((m) => [
                monthLabel({ month: m.month, partial: m.in_progress }),
                m.cumulative_difference_cents === null
                  ? "en curso"
                  : signed(m.cumulative_difference_cents),
              ])}
            />
          </div>
        </section>
        <section className="card annual-categories" aria-labelledby="categories-title">
          <div className="chart-heading">
            <p className="eyebrow">Dónde se va, mes a mes</p>
            <h2 id="categories-title">Gasto por categoría y mes</h2>
          </div>
          <CategoryMonths year={year} />
        </section>
      </div>
    </>
  );
}
