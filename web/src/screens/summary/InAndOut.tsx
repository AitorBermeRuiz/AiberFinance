import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { noIncomeSentence } from "./noIncomeSentence.ts";
import { percent } from "./percent.ts";

type Summary = components["schemas"]["Summary"];

export const signed = (cents: number) => (cents > 0 ? "+" : "") + formatCents(cents);

/** The month's income, opened to where it comes from; what is left between it and the expenses (a
 * difference, never savings), opened to its two parts; and what is still to go out, added to none
 * of them. */
export function InAndOut({ summary }: { summary: Summary }) {
  const { difference } = summary;
  return (
    <section className="card facts" aria-labelledby="in-and-out-title">
      <h2 id="in-and-out-title">Entra y sale</h2>
      <Income summary={summary} />
      <details>
        <summary className="fact">
          <span>Diferencia</span>
          <span className="amount">{signed(difference.total_cents)}</span>
        </summary>
        <div className="fact-body">
          <ul aria-label="Partes de la diferencia">
            <li>
              Personal <span className="amount">{signed(difference.personal_cents)}</span>
            </li>
            <li>
              Piso <span className="amount">{signed(difference.flat_cents)}</span>
            </li>
          </ul>
          <p className="muted">Ingresos menos gastos. No es el saldo de ninguna cuenta.</p>
        </div>
      </details>
      <p className="fact">
        <span>Aún por salir</span>
        <span className="amount">{formatCents(summary.expected_cents)}</span>
        <small>Pagos previstos, aparte de la diferencia</small>
      </p>
    </section>
  );
}

/** Rentas is opened by asset: each shows its result (collected minus paid), which a month may
 * leave below zero. */
function Income({ summary }: { summary: Summary }) {
  const lines = summary.income_by_category;
  const income = summary.year.find((m) => m.month === summary.month)?.income_cents ?? 0;
  const entered = lines.filter((c) => c.cents > 0);
  const total = entered.reduce((sum, c) => sum + c.cents, 0);
  return (
    <details>
      <summary className="fact">
        <span>Ingresos</span>
        <span className="amount">{formatCents(income)}</span>
      </summary>
      <div className="fact-body">
        {entered.length === 0 && <p className="muted">{noIncomeSentence(lines.length)}</p>}
        {lines.length > 0 && (
          <ul aria-label="Ingresos por categoría">
            {lines.flatMap((c) => [
              <li key={c.category}>
                {/* One asset is named on its category's line; more have a line each. */}
                {[
                  c.category,
                  c.assets.length === 1 && c.assets[0]?.asset,
                  c.cents > 0 && entered.length > 1 && percent.format(c.cents / total),
                ]
                  .filter(Boolean)
                  .join(" · ")}{" "}
                <span className="amount">{formatCents(c.cents)}</span>
              </li>,
              ...(c.assets.length > 1 ? c.assets : []).map((a) => (
                <li key={`${c.category} ${a.asset}`} className="muted">
                  {a.asset} <span className="amount">{formatCents(a.cents)}</span>
                </li>
              )),
            ])}
          </ul>
        )}
        {/* A line can be below zero while its asset made money: this is the asset's whole result. */}
        {summary.asset_results
          .filter((a) => a.cents < 0)
          .map((a) => (
            <p key={a.asset} className="muted">
              {a.asset} restó {formatCents(-a.cents)} este mes.
            </p>
          ))}
      </div>
    </details>
  );
}
