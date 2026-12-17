import "./summary.css";
import type { components } from "../../api/schema.ts";
import { useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { CategoryName } from "../categories/CategoryName.tsx";
import { DailyLine, Figures, YearBars } from "./charts.tsx";
import { StatementsBlock } from "./StatementsBlock.tsx";

type Summary = components["schemas"]["Summary"];
type Totals = components["schemas"]["MonthSummary"];

const monthName = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const dayAndMonth = new Intl.DateTimeFormat("es-ES", { day: "numeric", month: "long" });
const percent = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 1 });
// Each category keeps one colour in every chart (tokens.css); the rest are added up in --ink.
const COLOURS = new Map([
  ["Alimentación", "var(--accent)"],
  ["Transporte", "var(--transport)"],
  ["Ocio", "var(--leisure)"],
  ["Salud", "var(--health)"],
]);
const REST = "var(--ink)";

/** The start screen: this month in detail, and the year it belongs to. */
export function SummaryScreen({ onOpenReconciliation }: { onOpenReconciliation: () => void }) {
  // No month: the service says which month is this one, on its own clock.
  const [summary] = useRead("/api/summary", "No se ha podido leer el Resumen.");
  // The month's own totals are its entry in the year: the same figures as the inbox's.
  const totals =
    summary.state === "read"
      ? summary.data.year.find((m) => m.month === summary.data.month)
      : undefined;

  return (
    <section aria-busy={summary.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Entiende tu mes</p>
          <h1>Resumen</h1>
          <p className="lede">Dónde se va tu dinero, sin perder de vista lo importante.</p>
        </div>
        {summary.state === "read" && (
          <p className="period">
            {monthName.format(new Date(`${summary.data.month}-01T12:00`))}
            {totals?.partial && "*"}
            {totals?.partial && summary.data.days.length > 0 && (
              <small>
                Hasta el {dayAndMonth.format(new Date(`${summary.data.days.at(-1)?.date}T12:00`))}
              </small>
            )}
          </p>
        )}
      </div>
      {summary.state !== "read" ? (
        <p className="muted" role="status">
          {summary.state === "reading" ? "Leyendo…" : summary.why}
        </p>
      ) : (
        <>
          <p className="context muted">
            Con lo pendiente como propuesto
            {totals?.partial && " · * mes en curso, cifras provisionales"}
          </p>
          {totals && <MonthFigures totals={totals} />}
          <StatementsBlock summary={summary.data} onOpenReconciliation={onOpenReconciliation} />
          <div className="summary-grid">
            <section className="card" aria-labelledby="categories-title">
              <ChartHeading
                eyebrow="Dónde se va"
                title="Gasto por categoría"
                id="categories-title"
              />
              <Categories summary={summary.data} />
            </section>
            <section className="card" aria-labelledby="days-title">
              <ChartHeading
                eyebrow="El ritmo del mes"
                title="Así se acumula tu gasto"
                id="days-title"
              />
              <DailyLine summary={summary.data} partial={totals?.partial ?? false} />
            </section>
            <section className="card annual" aria-labelledby="year-title">
              <ChartHeading eyebrow="El año" title="Ingresos y gastos, mes a mes" id="year-title" />
              <YearBars summary={summary.data} />
            </section>
          </div>
        </>
      )}
    </section>
  );
}

function ChartHeading({ eyebrow, title, id }: { eyebrow: string; title: string; id: string }) {
  return (
    <div className="chart-heading">
      <p className="eyebrow">{eyebrow}</p>
      <h2 id={id}>{title}</h2>
    </div>
  );
}

/** Income, expenses and what is left between them: a difference, never savings. */
function MonthFigures({ totals }: { totals: Totals }) {
  const difference = totals.income_cents - totals.expenses_cents;
  return (
    <dl className="stats" aria-label="El mes, con lo pendiente como propuesto">
      <div>
        <dt className="eyebrow">Gastos del mes</dt>
        <dd>{formatCents(totals.expenses_cents)}</dd>
        <dd className="muted">Neto de reembolsos</dd>
      </div>
      <div>
        <dt className="eyebrow">Ingresos del mes</dt>
        <dd>{formatCents(totals.income_cents)}</dd>
        <dd className="muted">Sin traspasos entre tus cuentas</dd>
      </div>
      <div>
        <dt className="eyebrow">Diferencia</dt>
        <dd className={difference > 0 ? "lime" : undefined}>
          {difference > 0 ? "+" : ""}
          {formatCents(difference)}
        </dd>
        <dd className="muted">Ingresos menos gastos · no es saldo</dd>
      </div>
    </dl>
  );
}

/** A ring of the month's spending by category, its legend and every category's figures. */
function Categories({ summary }: { summary: Summary }) {
  const spent = summary.categories
    .filter((c) => c.spent_cents > 0)
    .sort((a, b) => b.spent_cents - a.spent_cents);
  const total = spent.reduce((sum, c) => sum + c.spent_cents, 0);
  if (spent.length === 0) return <p className="muted">Aún no hay gastos este mes.</p>;
  const rest = spent.filter((c) => !COLOURS.has(c.category));
  const slices = [
    ...spent.flatMap((c) => {
      const colour = COLOURS.get(c.category);
      return colour ? [{ name: c.category, cents: c.spent_cents, colour }] : [];
    }),
    // One category left keeps its name; more are added up into one slice.
    ...(rest.length > 0
      ? [
          {
            name: rest.length > 1 ? `Otras ${rest.length}` : (rest[0]?.category ?? ""),
            cents: rest.reduce((sum, c) => sum + c.spent_cents, 0),
            colour: REST,
          },
        ]
      : []),
  ];
  let before = 0;
  return (
    <>
      <div className="donut-layout">
        <div className="donut">
          <svg
            viewBox="0 0 280 280"
            role="img"
            aria-label="Reparto del gasto por categoría; las cifras están en la lista."
          >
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
            <span>Gasto del mes</span>
            <strong>{formatCents(total)}</strong>
          </p>
        </div>
        <ul className="legend" aria-label="Categorías">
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
      <div className="chart-foot">
        <span>Los reembolsos restan en la categoría del gasto que devuelven.</span>
        <Figures
          caption="Gasto por categoría"
          head={["Categoría", "Gasto", "Parte"]}
          rows={spent.map((c) => [
            c.category,
            formatCents(c.spent_cents),
            percent.format(c.spent_cents / total),
          ])}
        />
      </div>
    </>
  );
}
