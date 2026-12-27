import { formatCents } from "../../format/cents.ts";

// Axis labels in whole euros: "1.500 €".
const euros = new Intl.NumberFormat("es-ES", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
  useGrouping: "always",
});
const axis = (cents: number) => euros.format(cents / 100);
const MONTHS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];

/** A round step for three grid lines that reach past `largest`: 1, 2, 2.5 or 5 times a power
 * of ten, in cents. */
export function gridStep(largest: number): number {
  const wanted = Math.max(largest, 30_000) / 3;
  const power = 10 ** Math.floor(Math.log10(wanted));
  return ([1, 2, 2.5, 5, 10].find((f) => f * power >= wanted) ?? 10) * power;
}

/** Name of a month of the year ("Dic"), with * while it is in progress and † when it holds the
 * old spreadsheet's totals. */
export const monthLabel = (month: { month: string; partial: boolean; sheets: boolean }) =>
  `${MONTHS[Number(month.month.slice(5, 7)) - 1]}${month.partial ? "*" : ""}${month.sheets ? "†" : ""}`;

/** A chart's figures as a table, closed until asked for. */
export function Figures({
  summary = "Ver cifras",
  caption,
  head,
  rows,
}: {
  summary?: string;
  caption: string;
  head: string[];
  rows: string[][];
}) {
  return (
    <details>
      <summary>{summary}</summary>
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            {head.map((name) => (
              <th key={name} scope="col">
                {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(([first, ...rest]) => (
            <tr key={first}>
              <th scope="row">{first}</th>
              {rest.map((cell, i) => (
                <td key={head[i + 1]}>{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

/** The amounts a chart is read against, as lines behind it: `below` steps under 0, three over it.
 * The labels keep their own size, on the right, whatever the chart's width. */
export function Axis({ step, below = 0 }: { step: number; below?: number }) {
  return (
    <div className="axis" aria-hidden="true">
      {Array.from({ length: below + 4 }, (_, n) => (
        <div key={n} style={{ bottom: `${(n * 100) / (below + 3)}%` }}>
          <span>{axis((n - below) * step)}</span>
        </div>
      ))}
    </div>
  );
}

/** Grid lines with their labels: `below` steps under 0 at `bottom`, three steps over it at
 * `top`. */
function Grid({
  step,
  below = 0,
  left,
  right,
  bottom,
  top,
}: {
  step: number;
  below?: number;
  left: number;
  right: number;
  bottom: number;
  top: number;
}) {
  return Array.from({ length: below + 4 }, (_, n) => {
    const y = bottom - (n * (bottom - top)) / (below + 3);
    return (
      <g key={n}>
        <line className="gridline" x1={left} x2={right} y1={y} y2={y} />
        <text x={left - 9} y={y + 4} textAnchor="end">
          {axis((n - below) * step)}
        </text>
      </g>
    );
  });
}

/** One pair of bars: what came in and what went out, under a label. */
export type Pair = {
  label: string;
  income_cents: number;
  expenses_cents: number;
  /** The old spreadsheet's totals: drawn faded and named in the key. */
  sheets?: boolean;
};

/** Income and expenses of each month or year, side by side, with their figures as a table. */
export function PairBars({
  pairs,
  ariaLabel,
  caption,
  firstColumn,
  period,
  minSlots = 1,
  note,
}: {
  pairs: Pair[];
  ariaLabel: string;
  caption: string;
  firstColumn: string;
  period: "mes" | "año";
  /** Room for at least this many pairs: 12 for the months of a year, so a short year leaves its end empty. */
  minSlots?: number;
  note?: string;
}) {
  const figures = pairs.flatMap((m) => [m.income_cents, m.expenses_cents]);
  // Income is below zero in a month whose flat lost more than the rest brought in (ADR 0006):
  // its bar goes down from zero, with as many grid steps under zero as it needs.
  const lowest = Math.min(0, ...figures);
  const step = gridStep(Math.max(...figures, -lowest));
  const below = Math.ceil(-lowest / step);
  const [left, right, bottom, top] = [90, 830, 210, 20];
  const unit = (bottom - top) / ((below + 3) * step);
  const zero = bottom - below * step * unit;
  const bar = (cents: number) => ({
    y: cents > 0 ? zero - cents * unit : zero,
    height: Math.abs(cents) * unit,
  });
  const slot = (right - left) / Math.max(pairs.length, minSlots);
  return (
    <>
      <p className="chart-key">
        <span>
          <i className="income-key" />
          Ingresos del {period}
        </span>
        <span>
          <i className="expense-key" />
          Gastos del {period}
        </span>
        {pairs.some((m) => m.sheets) && <span>† Totales de Sheets</span>}
      </p>
      <div className="chart-scroll" data-months={minSlots === 12 || undefined}>
        <svg
          className="barchart"
          viewBox="0 0 850 250"
          role="img"
          aria-label={`${ariaLabel}. Las cifras están en la tabla.`}
        >
          <Grid step={step} below={below} left={left} right={right} bottom={bottom} top={top} />
          {pairs.map((m, i) => {
            const x = left + i * slot + 17;
            return (
              <g key={m.label} className={m.sheets ? "sheets" : undefined}>
                <rect className="income" x={x} {...bar(m.income_cents)} width={13} rx={3} />
                <rect className="expense" x={x + 17} {...bar(m.expenses_cents)} width={13} rx={3} />
                <text x={x + 15} y={235} textAnchor="middle">
                  {m.label}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <div className="chart-foot">
        {note && <span>{note}</span>}
        <Figures
          caption={caption}
          head={[firstColumn, "Ingresos", "Gastos", "Diferencia"]}
          rows={pairs.map((m) => [
            m.label,
            formatCents(m.income_cents),
            formatCents(m.expenses_cents),
            formatCents(m.income_cents - m.expenses_cents),
          ])}
        />
      </div>
    </>
  );
}
