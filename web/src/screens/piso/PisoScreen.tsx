import "./piso.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { spanishMonth } from "../../format/month.ts";
import { FlatReturn } from "./FlatReturn.tsx";
import { FlatYear } from "./FlatYear.tsx";
import { Heading } from "./Heading.tsx";
import { OwnFigures } from "./OwnFigures.tsx";
import { RentNotCollected } from "./RentNotCollected.tsx";
import { yearlyNote } from "./yearlyNote.ts";

type AssetMonth = components["schemas"]["AssetMonth"];

const signed = (cents: number) => (cents > 0 ? "+" : "") + formatCents(cents);
// "4/11", from 'YYYY-MM-DD'.
const dayAndMonth = (date: string) => `${Number(date.slice(8))}/${Number(date.slice(5, 7))}`;

/** The rented flat as an investment, measured by the money that comes in and goes out (ADR 0006).
 * Month and Year views; the owner's figures go beside them. */
export function PisoScreen() {
  const [assets, readAssets] = useRead("/api/assets", "No se ha podido leer el Piso.");
  // One flat: the fixed asset, the one a category points to. The owner's other origins (an
  // account that pays interest) have no expenses to measure and sort before it by name.
  const flat = assets.state === "read" ? assets.data.assets.find((a) => a.fixed) : undefined;
  const [view, setView] = useState<View>("month");
  // Each view keeps what was chosen in it while the other is shown. Empty: the service's own.
  const [month, setMonth] = useState("");
  const [year, setYear] = useState("");
  return (
    <section aria-busy={assets.state === "reading"}>
      {assets.state === "read" && flat ? (
        <>
          {view === "month" ? (
            <FlatMonth
              assetId={flat.id}
              chosen={month}
              onChoose={setMonth}
              views={<Views view={view} onChange={setView} />}
            />
          ) : (
            <FlatYear
              assetId={flat.id}
              chosen={year}
              onChoose={setYear}
              views={<Views view={view} onChange={setView} />}
            />
          )}
          {/* Keyed by the capital: writing or undoing it reads the return anew. */}
          <FlatReturn key={flat.capital_cents} assetId={flat.id} />
          <OwnFigures flat={flat} readAgain={readAssets} />
        </>
      ) : (
        <>
          <Heading />
          <p className="muted" role="status">
            {assets.state === "reading"
              ? "Leyendo…"
              : assets.state === "failed"
                ? assets.why
                : "Aún no hay un piso."}
          </p>
        </>
      )}
    </section>
  );
}

type View = "month" | "year";

/** Month or Year, as the Inbox switches its views. */
function Views({ view, onChange }: { view: View; onChange: (view: View) => void }) {
  return (
    <div className="views">
      {(["month", "year"] as const).map((name) => (
        <button
          key={name}
          type="button"
          aria-pressed={view === name}
          onClick={() => onChange(name)}
        >
          {name === "month" ? "Mes" : "Año"}
        </button>
      ))}
    </div>
  );
}

function FlatMonth({
  assetId,
  chosen,
  onChoose,
  views,
}: {
  assetId: number;
  chosen: string;
  onChoose: (month: string) => void;
  views: React.ReactNode;
}) {
  const [read] = useRead(
    chosen === "" ? `/api/assets/${assetId}/month` : `/api/assets/${assetId}/month?month=${chosen}`,
    "No se ha podido leer el Piso.",
  );
  const picker = (
    <label>
      Mes
      <input
        type="month"
        value={chosen === "" && read.state === "read" ? read.data.month : chosen}
        onChange={(event) => onChoose(event.currentTarget.value)}
      />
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
        <Month month={read.data} />
      )}
    </div>
  );
}

function Month({ month }: { month: AssetMonth }) {
  const note = yearlyNote(month.paid);
  return (
    <>
      <h2 className="month-title">{spanishMonth(month.month)}</h2>
      {month.sheets && <p className="muted">Totales de Sheets: salen de la hoja antigua.</p>}
      {month.rent_not_collected && <RentNotCollected month={month.month} />}
      <div className="flat-grid">
        <section className="card" aria-labelledby="collected-title">
          <div className="panel-header">
            <h2 id="collected-title">Cobrado</h2>
            <p className="total">{formatCents(month.collected_cents)}</p>
          </div>
          <ul className="rows">
            {month.collected.map((line, index) => (
              <li // biome-ignore lint/suspicious/noArrayIndexKey: lines have no id and never reorder
                key={index}
              >
                <span className="merchant">
                  {line.category} <span className="muted">· {dayAndMonth(line.date)}</span>
                </span>
                <span className="amount">{formatCents(line.cents)}</span>
              </li>
            ))}
          </ul>
        </section>
        <section className="card" aria-labelledby="paid-title">
          <div className="panel-header">
            <h2 id="paid-title">Pagado</h2>
            <p className="total">{formatCents(month.paid_cents)}</p>
          </div>
          {month.planned_cents !== null && (
            <p className="muted">Previsto: {formatCents(month.planned_cents)}</p>
          )}
          {note && <p className="muted">{note}</p>}
          <ul className="rows">
            {month.paid.map((line, index) => (
              <li // biome-ignore lint/suspicious/noArrayIndexKey: lines have no id and never reorder
                key={index}
              >
                <span className="merchant">
                  {line.name}
                  {line.yearly && <span className="muted"> · cada año</span>}
                  <span className="muted"> · {dayAndMonth(line.date)}</span>
                  {line.refunded_cents > 0 && (
                    <span className="muted">
                      {" "}
                      · {/* A refund of the category itself cost nothing: it only pays back. */}
                      {line.cost_cents === 0
                        ? "reembolso"
                        : `${formatCents(line.cost_cents)} − ${formatCents(line.refunded_cents)} devueltos`}
                    </span>
                  )}
                </span>
                <span className="amount">{formatCents(line.cents)}</span>
              </li>
            ))}
          </ul>
        </section>
        {month.expected.length > 0 && (
          <section className="card" aria-labelledby="expected-title">
            <div className="panel-header">
              <h2 id="expected-title">Esperado</h2>
              <p className="total">{formatCents(month.expected_cents)}</p>
            </div>
            <p className="muted">Aún no ha salido del banco; no cuenta en lo pagado.</p>
            <ul className="rows">
              {month.expected.map((line, index) => (
                <li // biome-ignore lint/suspicious/noArrayIndexKey: lines have no id and never reorder
                  key={index}
                >
                  <span className="merchant">
                    {line.name} <span className="muted">· día {line.day}</span>
                  </span>
                  <span className="amount">{formatCents(line.cents)}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
        <section className="card result" aria-labelledby="result-title">
          <div className="panel-header">
            <h2 id="result-title">Resultado</h2>
            <p className="total" data-gain={month.result_cents > 0}>
              {signed(month.result_cents)}
            </p>
          </div>
          <p className="muted">Cobrado − pagado</p>
          {month.expected.length > 0 && (
            <p className="muted">Con lo esperado, {signed(month.result_with_expected_cents)}</p>
          )}
        </section>
      </div>
    </>
  );
}
