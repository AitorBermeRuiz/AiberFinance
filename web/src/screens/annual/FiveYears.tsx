import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { CategoryName } from "../categories/CategoryName.tsx";
import { PairBars } from "../summary/charts.tsx";
import { HeadlineFigures } from "./HeadlineFigures.tsx";
import { differenceShare, signed } from "./OneYear.tsx";

type BudgetYear = components["schemas"]["BudgetYear"];

/** The last five closed years side by side: the year in progress is not compared. */
export function FiveYears({ year }: { year: BudgetYear }) {
  const closed = year.closed_years;
  if (closed.length === 0)
    return (
      <p className="card muted" role="status">
        Aún no hay años cerrados que comparar.
      </p>
    );
  const retired = new Set(year.categories.filter((c) => c.retired).map((c) => c.category));
  return (
    <>
      <p className="context muted">Solo años cerrados: el año en curso no se compara.</p>
      <HeadlineFigures
        label="Cifras de los años cerrados"
        figures={[
          {
            name: "Gasto medio al año",
            value: formatCents(year.average_closed_expenses_cents ?? 0),
          },
          ...closed.map((y) => ({
            name: `Diferencia registrada de ${y.year}`,
            value: signed(y.difference_cents),
            note: differenceShare(y),
          })),
        ]}
      />
      <div className="annual-grid">
        <section className="card" aria-labelledby="years-title">
          <div className="chart-heading">
            <p className="eyebrow">Los años</p>
            <h2 id="years-title">Ingresos y gastos, año a año</h2>
          </div>
          <PairBars
            pairs={closed.map((y) => ({ ...y, label: String(y.year) }))}
            ariaLabel="Ingresos y gastos de cada año cerrado"
            caption="Años cerrados"
            firstColumn="Año"
            period="año"
          />
        </section>
        <section className="card annual-categories" aria-labelledby="years-categories-title">
          <div className="chart-heading">
            <p className="eyebrow">Dónde se va, año a año</p>
            <h2 id="years-categories-title">Gasto por categoría y año</h2>
          </div>
          <div className="chart-scroll">
            <table
              className="year-table category-months"
              aria-label="Gasto de cada categoría en cada año cerrado"
            >
              <thead>
                <tr>
                  <th scope="col">Categoría</th>
                  {closed.map((y) => (
                    <th key={y.year} scope="col">
                      {y.year}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {closed[0]?.categories
                  .map((c, row) => ({ c, row }))
                  .filter(({ row }) => closed.some((y) => y.categories[row]?.spent_cents))
                  .map(({ c, row }) => (
                    <tr key={c.category}>
                      <th scope="row">
                        {retired.has(c.category) ? (
                          `${c.category} (retirada)`
                        ) : (
                          <CategoryName name={c.category} />
                        )}
                      </th>
                      {closed.map((y) => (
                        <td key={y.year}>{formatCents(y.categories[row]?.spent_cents ?? 0)}</td>
                      ))}
                    </tr>
                  ))}
              </tbody>
              <tfoot>
                <tr>
                  <th scope="row">Total</th>
                  {closed.map((y) => (
                    <td key={y.year}>{formatCents(y.expenses_cents)}</td>
                  ))}
                </tr>
              </tfoot>
            </table>
          </div>
        </section>
      </div>
    </>
  );
}
