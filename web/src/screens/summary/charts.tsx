import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { CategoryName } from "../categories/CategoryName.tsx";

type Summary = components["schemas"]["Summary"];

// Axis labels in whole euros: "1.500 €".
const euros = new Intl.NumberFormat("es-ES", {
  style: "currency",
  currency: "EUR",
  maximumFractionDigits: 0,
  useGrouping: "always",
});
const axis = (cents: number) => euros.format(cents / 100);
const MONTHS = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"];
const dayAndMonth = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "short" });
// Noon, so no time zone moves a date into the day before.
const dayOf = (date: string) => dayAndMonth.format(new Date(`${date}T12:00`));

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

/** The month's net spending added up day by day, up to today while the month is in progress. */
export function DailyLine({ summary, partial }: { summary: Summary; partial: boolean }) {
  // Day 0 of the next month is this month's last day.
  const daysInMonth = new Date(
    Number(summary.month.slice(0, 4)),
    Number(summary.month.slice(5, 7)),
    0,
  ).getDate();
  const last = summary.days.at(-1);
  const step = gridStep(last?.spent_cents ?? 0);
  const [left, right, bottom, top] = [
    90, 830, 210, 20,
  ] /* the year chart's plot box, so both line up */;
  const x = (date: string) =>
    left + ((Number(date.slice(8)) - 1) * (right - left)) / (daysInMonth - 1);
  const y = (cents: number) => bottom - (cents * (bottom - top)) / (3 * step);
  const points = summary.days.map((day) => `${x(day.date)},${y(day.spent_cents)}`).join(" ");
  const ticks = [1, 8, 15, 22, daysInMonth].map(
    (d) => `${summary.month}-${String(d).padStart(2, "0")}`,
  );
  return (
    <>
      {last && (
        <p className="chart-metric">
          <strong>{formatCents(last.spent_cents)}</strong>
          <span>registrados hasta el {dayOf(last.date)}</span>
        </p>
      )}
      <svg
        className="linechart"
        viewBox="0 0 850 256"
        role="img"
        aria-label={`Gasto neto acumulado por día${last ? `, hasta ${formatCents(last.spent_cents)} el ${dayOf(last.date)}` : ""}. Las cifras están en la tabla.`}
      >
        <Grid step={step} left={left} right={right} bottom={bottom} top={top} />
        {partial && last && (
          <>
            <rect
              className="to-come"
              x={x(last.date)}
              y={top}
              width={right - x(last.date)}
              height={bottom - top}
            />
            {/* Only where it fits, even at the phone's larger text: not in the month's last days. */}
            {right - x(last.date) >= 305 && (
              <text x={(x(last.date) + right) / 2} y={(top + bottom) / 2} textAnchor="middle">
                Mes por completar
              </text>
            )}
          </>
        )}
        <polyline className="line" points={points} />
        {ticks.map((date) => (
          <text key={date} x={x(date)} y={242} textAnchor="middle">
            {dayOf(date)}
          </text>
        ))}
      </svg>
      <div className="chart-foot">
        <span>Por fecha del gasto, descontando sus reembolsos.</span>
        <Figures
          caption="Gasto neto acumulado"
          head={["Día", "Acumulado"]}
          rows={summary.days.map((day) => [dayOf(day.date), formatCents(day.spent_cents)])}
        />
      </div>
    </>
  );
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

/** Income and expenses of each month of the Summary's year. */
export function YearBars({ summary }: { summary: Summary }) {
  return (
    <PairBars
      pairs={summary.year.map((m) => ({ ...m, label: monthLabel(m) }))}
      ariaLabel={`Ingresos y gastos de cada mes de ${summary.month.slice(0, 4)}`}
      caption={summary.month.slice(0, 4)}
      firstColumn="Mes"
      period="mes"
      minSlots={12}
      note={
        [
          summary.year.some((m) => m.partial) &&
            "* Mes en curso: no se compara como un mes cerrado.",
          summary.year.some((m) => m.sheets) &&
            "† Totales de Sheets: no se comparan con los demás meses.",
        ]
          .filter(Boolean)
          .join(" ") || undefined
      }
    />
  );
}

export const percent = new Intl.NumberFormat("es-ES", {
  style: "percent",
  maximumFractionDigits: 1,
});
/** The chart colours in order, tokens of tokens.css; the last one adds up the rest. */
export const SERIES = [
  "var(--series-1)",
  "var(--series-2)",
  "var(--series-3)",
  "var(--series-4)",
  "var(--series-5)",
] as const;

/** A ring of positive amounts with its legend: each slice's name, share and figure. */
export function Ring({
  slices,
  total,
  ringLabel,
  centre,
  legendLabel,
}: {
  slices: { name: string; cents: number; colour: string }[];
  total: number;
  ringLabel: string;
  centre: string;
  legendLabel: string;
}) {
  let before = 0;
  return (
    <div className="donut-layout">
      <div className="donut">
        <svg viewBox="0 0 280 280" role="img" aria-label={ringLabel}>
          {slices.map((slice) => {
            const share = (slice.cents * 100) / total;
            const offset = -before;
            before += share;
            return (
              <circle
                key={slice.name}
                cx={140}
                cy={140}
                r={105}
                pathLength={100}
                stroke={slice.colour}
                strokeDasharray={`${share} ${100 - share}`}
                strokeDashoffset={offset}
                transform="rotate(-90 140 140)"
              />
            );
          })}
        </svg>
        <p className="donut-center">
          <span>{centre}</span>
          <strong>{formatCents(total)}</strong>
        </p>
      </div>
      <ul className="legend" aria-label={legendLabel}>
        {slices.map((slice) => (
          <li key={slice.name}>
            <span className="swatch" style={{ background: slice.colour }} />
            <span>
              <CategoryName name={slice.name} />
              <small>{percent.format(slice.cents / total)}</small>
            </span>
            <strong>{formatCents(slice.cents)}</strong>
          </li>
        ))}
      </ul>
    </div>
  );
}
