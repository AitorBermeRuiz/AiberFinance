import type { components } from "../../api/schema.ts";
import { useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { formatDay } from "../../format/day.ts";
import { Figures } from "../summary/charts.tsx";

type Part = components["schemas"]["NetWorthPart"];
type NetWorthYear = components["schemas"]["NetWorthYear"];

const PENDING = "https://github.com/AitorBermeRuiz/AiberFinance/issues/103";

/** A part's figure, or why it is missing: never 0. */
const said = (part: Part) =>
  part.cents !== null
    ? formatCents(part.cents)
    : part.missing === "before_start"
      ? `antes del arranque (${formatDay(part.start_date ?? "")})`
      : "Sin apuntar";

/** Net worth at cost at the chosen year's end (today, starred, for the year in progress):
 * what was put in, not what it is worth, which waits for #103. */
export function NetWorth({ year }: { year: number }) {
  const [read] = useRead("/api/net-worth", "No se ha podido leer el patrimonio a coste.");
  if (read.state !== "read")
    return (
      <p className="card muted" role="status">
        {read.state === "reading" ? "Leyendo el patrimonio…" : read.why}
      </p>
    );
  const shown = read.data.years.find((y) => y.year === year);
  if (!shown) return null;
  return (
    <section className="card net-worth" aria-labelledby="net-worth-title">
      <div className="chart-heading">
        <p className="eyebrow">Lo puesto, no lo que vale</p>
        <h2 id="net-worth-title">Patrimonio a coste</h2>
      </div>
      <p className="muted">
        A {formatDay(shown.as_of)}
        {shown.in_progress && "*"}: suma lo que se sabe y dice qué falta.
      </p>
      <p className="net-worth-total">{formatCents(shown.total_cents)}</p>
      <StackedBar year={shown} />
      <ul
        className="net-worth-parts"
        aria-label={`Partes del patrimonio a ${formatDay(shown.as_of)}`}
      >
        {shown.parts.map((p) => (
          <li key={p.name} className={p.cents === null ? "muted" : undefined}>
            <span>{p.name}</span> <strong>{said(p)}</strong>
          </li>
        ))}
        <li className="muted">
          <span>Valor del piso</span>
          <strong>
            falta, <a href={PENDING}>#103</a>
          </strong>
        </li>
        <li className="muted">
          <span>Valor de las inversiones</span>
          <strong>
            falta, <a href={PENDING}>#103</a>
          </strong>
        </li>
      </ul>
      <p className="muted">
        Lo puesto en el piso es la cifra de hoy, sin fecha. De la deuda solo cuenta lo devuelto
        desde el primer apunte.
      </p>
      <div className="chart-scroll">
        <Figures
          caption="Patrimonio a coste al cierre de cada año"
          head={["Año", ...shown.parts.map((p) => p.name), "Total"]}
          rows={read.data.years.map((y) => [
            `${y.year}${y.in_progress ? "*" : ""}`,
            ...shown.parts.map((p) => said(y.parts.find((q) => q.name === p.name) ?? p)),
            formatCents(y.total_cents),
          ])}
        />
      </div>
    </section>
  );
}

/** The known parts side by side, each as wide as its share; the list below names them. */
function StackedBar({ year }: { year: NetWorthYear }) {
  const known = year.parts.filter((p) => p.cents !== null && p.cents > 0);
  const sum = known.reduce((total, p) => total + (p.cents ?? 0), 0);
  return (
    <div className="net-worth-bar" aria-hidden="true">
      {known.map((p, i) => (
        <span
          key={p.name}
          className={`net-worth-segment part-${i % 6}`}
          style={{ width: `${((p.cents ?? 0) * 100) / sum}%` }}
        />
      ))}
    </div>
  );
}
