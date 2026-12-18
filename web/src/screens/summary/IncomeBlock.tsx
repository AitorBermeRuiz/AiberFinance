import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { Figures, Ring } from "./charts.tsx";

type Summary = components["schemas"]["Summary"];

const percent = new Intl.NumberFormat("es-ES", { style: "percent", maximumFractionDigits: 1 });
// One colour per slice, in order; the tokens of tokens.css.
const COLOURS = [
  "var(--accent)",
  "var(--transport)",
  "var(--leisure)",
  "var(--health)",
  "var(--ink)",
];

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
      colour: COLOURS[i % COLOURS.length] ?? "",
    }));
  const total = slices.reduce((sum, s) => sum + s.cents, 0);
  const lost = lines.flatMap((c) => c.assets).filter((a) => a.cents < 0);
  return (
    <section className="card" aria-labelledby="income-title">
      <div className="chart-heading">
        <p className="eyebrow">De dónde entra</p>
        <h2 id="income-title">Ingresos por categoría</h2>
      </div>
      {slices.length === 0 ? (
        <p className="muted">Aún no hay ingresos este mes.</p>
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
          El piso restó {formatCents(-asset.cents)} este mes.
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
