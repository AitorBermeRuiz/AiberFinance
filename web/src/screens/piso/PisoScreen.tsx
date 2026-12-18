import "./piso.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { spanishMonth } from "../../format/month.ts";
import { RentNotCollected } from "./RentNotCollected.tsx";
import { yearlyNote } from "./yearlyNote.ts";

type AssetMonth = components["schemas"]["AssetMonth"];

const signed = (cents: number) => (cents > 0 ? "+" : "") + formatCents(cents);
// "4/11", from 'YYYY-MM-DD'.
const dayAndMonth = (date: string) => `${Number(date.slice(8))}/${Number(date.slice(5, 7))}`;

/** The rented flat as an investment, measured by the money that comes in and goes out (ADR 0006).
 * The Month view for now; the Year view and the owner's figures go beside it. */
export function PisoScreen() {
  const [assets] = useRead("/api/assets", "No se ha podido leer el Piso.");
  // One flat: the first asset. A second one would need a choice here.
  const flat = assets.state === "read" ? assets.data.assets[0] : undefined;
  return (
    <section aria-busy={assets.state === "reading"}>
      {assets.state === "read" && flat ? (
        <FlatMonth assetId={flat.id} />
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

function Heading({ month }: { month?: React.ReactNode }) {
  return (
    <div className="page-heading">
      <div>
        <p className="eyebrow">Inversión</p>
        <h1>Piso</h1>
        <p className="lede">Lo que entra y lo que sale del banco por el piso alquilado.</p>
      </div>
      {month}
    </div>
  );
}

function FlatMonth({ assetId }: { assetId: number }) {
  // Empty: the service says which month is this one, on its own clock.
  const [chosen, setChosen] = useState("");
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
        onChange={(event) => setChosen(event.currentTarget.value)}
      />
    </label>
  );
  return (
    <div aria-busy={read.state === "reading"}>
      <Heading month={picker} />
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
                      · {formatCents(line.cost_cents)} − {formatCents(line.refunded_cents)}{" "}
                      devueltos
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
