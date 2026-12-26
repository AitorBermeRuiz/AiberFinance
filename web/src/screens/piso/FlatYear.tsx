import type React from "react";
import { useRef } from "react";
import { useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { monthName } from "../../format/month.ts";
import { Heading } from "./Heading.tsx";

const signed = (cents: number) => (cents > 0 ? "+" : "") + formatCents(cents);

/** The flat's year, month by month. A yearly payment counts whole in its month, so a month
 * is read against the year's total and monthly average. */
export function FlatYear({
  assetId,
  chosen,
  onChoose,
  views,
}: {
  assetId: number;
  chosen: string;
  onChoose: (year: string) => void;
  views: React.ReactNode;
}) {
  // The years last read: the picker stays while a year is read and when it cannot be.
  const lastYears = useRef<number[]>([]);
  const [read] = useRead(
    chosen === "" ? `/api/assets/${assetId}/year` : `/api/assets/${assetId}/year?year=${chosen}`,
    "No se ha podido leer el Piso.",
  );
  if (read.state === "read") lastYears.current = read.data.years;
  // Empty: the service says which year is this one, on its own clock.
  const shown = read.state === "read" ? read.data.year : Number(chosen || new Date().getFullYear());
  const picker = (
    <label>
      Año
      <select value={shown} onChange={(event) => onChoose(event.currentTarget.value)}>
        {[...new Set([...lastYears.current, shown])].sort().map((year) => (
          <option key={year} value={year}>
            {year}
          </option>
        ))}
      </select>
    </label>
  );
  return (
    <div aria-busy={read.state === "reading"}>
      <Heading
        controls={
          <>
            {views}
            {picker}
          </>
        }
      />
      {read.state !== "read" ? (
        <p className="muted" role="status">
          {read.state === "reading" ? "Leyendo…" : read.why}
        </p>
      ) : (
        <section className="card" aria-labelledby="year-title">
          <h2 id="year-title" className="month-title">
            {read.data.year}
          </h2>
          <table className="year-table">
            <thead>
              <tr>
                <th scope="col">Mes</th>
                <th scope="col">Cobrado</th>
                <th scope="col">Pagado</th>
                <th scope="col">Resultado</th>
              </tr>
            </thead>
            <tbody>
              {read.data.months.map((row) => (
                <tr key={row.month}>
                  <th scope="row" className="month-name">
                    {monthName(row.month)}
                    {row.in_progress && "*"}
                    {row.sheets && "†"}
                  </th>
                  <td>{formatCents(row.collected_cents)}</td>
                  <td>{formatCents(row.paid_cents)}</td>
                  <td data-gain={row.result_cents > 0}>{signed(row.result_cents)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {read.data.months.some((row) => row.in_progress) && (
            <p className="muted">* Mes en curso: no entra en la media.</p>
          )}
          {read.data.months.some((row) => row.sheets) && (
            <p className="muted">
              † Totales de Sheets
              {read.data.only_sheets
                ? ": el año entero sale de la hoja antigua."
                : ": no entran en el total ni en la media."}
            </p>
          )}
          <dl className="year-totals">
            <div>
              <dt>Total del año</dt>
              <dd data-gain={read.data.total_cents > 0}>{signed(read.data.total_cents)}</dd>
            </div>
            <div>
              <dt>Media mensual</dt>
              <dd data-gain={(read.data.average_cents ?? 0) > 0}>
                {read.data.average_cents === null
                  ? "Aún sin meses cerrados"
                  : signed(read.data.average_cents)}
              </dd>
            </div>
          </dl>
        </section>
      )}
    </div>
  );
}
