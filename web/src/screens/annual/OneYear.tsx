import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { monthName } from "../../format/month.ts";
import { monthLabel, PairBars } from "../summary/charts.tsx";
import { CategoryMonths } from "./CategoryMonths.tsx";
import { HeadlineFigures } from "./HeadlineFigures.tsx";

type BudgetYear = components["schemas"]["BudgetYear"];
type Totals = components["schemas"]["Figures"];

export const signed = (cents: number) => (cents > 0 ? "+" : "") + formatCents(cents);

/** The difference's share of the income, when there is any income. */
export const differenceShare = (totals: Totals) =>
  totals.difference_percent === null ? undefined : `${totals.difference_percent} % de los ingresos`;

const differenceText = (totals: Totals) =>
  [signed(totals.difference_cents), differenceShare(totals) && `(${differenceShare(totals)})`]
    .filter(Boolean)
    .join(" ");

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
        <HeadlineFigures
          label={`Cifras de ${year.year}`}
          figures={[
            { name: "Ingresos personales", value: formatCents(figures.income_cents) },
            { name: "Gastos netos", value: formatCents(figures.expenses_cents) },
            {
              name: "Diferencia registrada",
              value: signed(figures.difference_cents),
              note: differenceShare(figures),
            },
            ...(most
              ? [
                  {
                    name: "Mes con más gasto",
                    value: formatCents(most.expenses_cents),
                    note: monthName(most.month),
                  },
                ]
              : []),
          ]}
          footnote={
            <p className="muted" role="status">
              {previous
                ? `Los mismos meses de ${previous.year}: gastos ${formatCents(previous.expenses_cents)}, diferencia ${differenceText(previous)}.`
                : "Sin datos del año anterior para comparar."}
            </p>
          }
        />
      ) : (
        <p className="card muted" role="status">
          Aún no hay meses cerrados en {year.year}.
        </p>
      )}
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
            {/* Its own summary: PairBars above already offers «Ver cifras» in this card. */}
            <details>
              <summary>Ver la diferencia acumulada</summary>
              <table>
                <caption>Diferencia acumulada de los meses cerrados</caption>
                <thead>
                  <tr>
                    <th scope="col">Mes</th>
                    <th scope="col">Acumulada</th>
                  </tr>
                </thead>
                <tbody>
                  {year.months.map((m) => (
                    <tr key={m.month}>
                      <th scope="row">{monthLabel({ month: m.month, partial: m.in_progress })}</th>
                      <td>
                        {m.cumulative_difference_cents === null
                          ? "en curso"
                          : signed(m.cumulative_difference_cents)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </details>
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
