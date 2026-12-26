import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { spanishMonth } from "../../format/month.ts";
import { CategoryName } from "../categories/CategoryName.tsx";
import { monthLabel } from "../summary/charts.tsx";

type BudgetYear = components["schemas"]["BudgetYear"];

/** Spent per category and month with the month's cap beside it; the last row is each month's
 * expense total, the figure the Inbox shows. Under it, every cap with the month it started. */
export function CategoryMonths({ year }: { year: BudgetYear }) {
  const changed = year.categories.filter((c) => c.cap_changes.length > 0);
  return (
    <>
      <div className="chart-scroll" data-months>
        <table
          className="year-table category-months by-month"
          aria-label={`Gasto de cada categoría en cada mes de ${year.year}, con su tope al lado`}
        >
          <thead>
            <tr>
              <th scope="col">Categoría</th>
              {year.months.map((m) => (
                <th key={m.month} scope="col">
                  {monthLabel({ ...m, partial: m.in_progress })}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {year.categories.map((c) => (
              <tr key={c.category}>
                <th scope="row">
                  {c.retired ? `${c.category} (retirada)` : <CategoryName name={c.category} />}
                </th>
                {c.months.map((m) => (
                  <td key={m.month}>
                    {formatCents(m.spent_cents)}
                    {m.cap_cents !== null && (
                      <span className="muted"> de {formatCents(m.cap_cents)}</span>
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr>
              <th scope="row">Total</th>
              {year.months.map((m) => (
                <td key={m.month}>{formatCents(m.expenses_cents)}</td>
              ))}
            </tr>
          </tfoot>
        </table>
      </div>
      {year.months.some((m) => m.sheets) && (
        <p className="muted">† Totales de Sheets: no llevan tope.</p>
      )}
      {changed.length > 0 && (
        <details className="cap-changes">
          <summary>Ver cambios</summary>
          <ul>
            {changed.map((c) => (
              <li key={c.category}>
                <strong>{c.category}</strong>
                <ul>
                  {[...c.cap_changes].reverse().map((change) => (
                    <li key={change.from_month}>
                      {formatCents(change.amount_cents)} desde {spanishMonth(change.from_month)}
                      {change.previous_cents !== null &&
                        ` · antes ${formatCents(change.previous_cents)}`}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
