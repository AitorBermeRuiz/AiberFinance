import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { Figures, percent, Ring, SERIES } from "./charts.tsx";
import { noIncomeSentence } from "./noIncomeSentence.ts";

type Summary = components["schemas"]["Summary"];

/** The month's income by category as a ring of its positive amounts. Rentas is opened by asset:
 * each shows its result (collected minus paid), which a month may leave below zero. A negative
 * cannot be a slice, so a note says what the flat subtracted. */
export function IncomeBlock({ summary }: { summary: Summary }) {
  const lines = summary.income_by_category;
  const slices = lines
    .filter((c) => c.cents > 0)
    .map((c, i) => ({
      name: c.category,
      cents: c.cents,
      colour: SERIES[i % SERIES.length] ?? "",
    }));
  const total = slices.reduce((sum, s) => sum + s.cents, 0);
  // An entry can be below zero while its asset made money: the note is the asset's whole result.
  const lost = summary.asset_results.filter((a) => a.cents < 0);
  return (
    <section className="card" aria-labelledby="income-title">
      <div className="chart-heading">
        <p className="eyebrow">De dónde entra</p>
        <h2 id="income-title">Ingresos por categoría</h2>
      </div>
      {slices.length === 0 ? (
        <p className="muted">{noIncomeSentence(lines.length)}</p>
      ) : (
        <Ring
          slices={slices}
          total={total}
          ringLabel="Reparto de los ingresos por categoría; las cifras están en la lista."
          centre="Ingresos del mes"
          legendLabel="Categorías de ingreso"
        />
      )}
      {lost.map((asset) => (
        <p key={asset.asset} className="note">
          {asset.asset} restó {formatCents(-asset.cents)} este mes.
        </p>
      ))}
      <div className="chart-foot">
        <span>El piso cuenta por su resultado: cobrado menos pagado.</span>
        {lines.length > 0 && (
          <Figures
            caption="Ingresos por categoría"
            head={["Categoría", "Ingresos", "Parte"]}
            rows={lines.flatMap((c) => [
              [
                c.category,
                formatCents(c.cents),
                c.cents > 0 && total > 0 ? percent.format(c.cents / total) : "—",
              ],
              ...c.assets.map((a) => [`${c.category} · ${a.asset}`, formatCents(a.cents), "—"]),
            ])}
          />
        )}
      </div>
    </section>
  );
}
