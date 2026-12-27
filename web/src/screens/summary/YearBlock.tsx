import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { monthName } from "../../format/month.ts";
import { Axis, Figures, gridStep, monthLabel } from "./charts.tsx";
import { signed } from "./InAndOut.tsx";

type Summary = components["schemas"]["Summary"];

/** Income and expenses of each month of the Summary's year. Pressing a month shows its figures. */
export function YearBlock({ summary: { month, year } }: { summary: Summary }) {
  const [chosen, setChosen] = useState(month);
  const shown = year.find((m) => m.month === chosen);
  const figures = year.flatMap((m) => [m.income_cents, m.expenses_cents]);
  // Income is below zero in a month whose flat lost more than the rest brought in (ADR 0006):
  // its bar goes down from zero, with as many steps under zero as it needs.
  const lowest = Math.min(0, ...figures);
  const step = gridStep(Math.max(...figures, -lowest));
  const below = Math.ceil(-lowest / step);
  const percent = (cents: number) => (cents * 100) / ((below + 3) * step);
  const bar = (cents: number) => ({
    bottom: `${percent(below * step + Math.min(0, cents))}%`,
    height: `${percent(Math.abs(cents))}%`,
  });
  return (
    <section className="card year" aria-labelledby="year-title">
      <h2 id="year-title">Ingresos y gastos, mes a mes</h2>
      {shown && (
        <>
          <p className="chosen">
            {monthName(shown.month)}
            {shown.partial && ", en curso"}
            {shown.sheets && ", total de Sheets"}
          </p>
          <dl className="against">
            <div>
              <dt>
                <i className="income" />
                Ingresos
              </dt>
              <dd>{formatCents(shown.income_cents)}</dd>
            </div>
            <div>
              <dt>
                <i className="expense" />
                Gastos
              </dt>
              <dd>{formatCents(shown.expenses_cents)}</dd>
            </div>
            <div>
              <dt>Diferencia</dt>
              <dd>{signed(shown.income_cents - shown.expenses_cents)}</dd>
            </div>
          </dl>
        </>
      )}
      <div className="months">
        <Axis step={step} below={below} />
        {year.map((m) => {
          const label = monthLabel(m);
          return (
            <button
              key={m.month}
              type="button"
              className={m.sheets ? "sheets" : undefined}
              aria-label={label}
              aria-pressed={m.month === chosen}
              onClick={() => setChosen(m.month)}
            >
              <span className="pair">
                <i className="income" style={bar(m.income_cents)} />
                <i className="expense" style={bar(m.expenses_cents)} />
              </span>
              {/* A phone has room for the initial alone. */}
              <span>
                {label[0]}
                <span className="rest">{label.slice(1, 3)}</span>
                {label.slice(3)}
              </span>
            </button>
          );
        })}
      </div>
      <div className="chart-foot">
        <div>
          {year.some((m) => m.partial) && <p>* Mes en curso: no se compara como un mes cerrado.</p>}
          {year.some((m) => m.sheets) && (
            <p>† Totales de Sheets: no se comparan con los demás meses.</p>
          )}
        </div>
        <Figures
          caption={month.slice(0, 4)}
          head={["Mes", "Ingresos", "Gastos", "Diferencia"]}
          rows={year.map((m) => [
            monthLabel(m),
            formatCents(m.income_cents),
            formatCents(m.expenses_cents),
            signed(m.income_cents - m.expenses_cents),
          ])}
        />
      </div>
    </section>
  );
}
