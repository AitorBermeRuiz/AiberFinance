import { useContext } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { Descriptions } from "../categories/CategoryName.tsx";
import { percent } from "./percent.ts";

type Schemas = components["schemas"];

/** A colour says a line's place this month, never which category it is; past the fourth, all are
 * the rest. */
const colour = (place: number) => `var(--series-${Math.min(place + 1, 5)})`;

/** Where the money goes: every category with movements, the largest first, under one bar that shows
 * their shares, each against its cap. Refunds may leave one below zero: it has no share. Opened, a
 * row says what it holds and leads to its movements. */
export function SpendingByCategory({
  categories,
  budget,
  onOpenMovements,
}: {
  categories: Schemas["CategorySpent"][];
  /** The month's caps, or null when they could not be read. */
  budget: Schemas["Budget"] | null;
  onOpenMovements: (category: string) => void;
}) {
  const descriptions = useContext(Descriptions);
  const caps = new Map(budget?.categories.map((c) => [c.category, c.cap_cents]));
  const lines = categories
    .filter((c) => c.spent_cents !== 0)
    .sort((a, b) => b.spent_cents - a.spent_cents);
  const spent = lines.filter((c) => c.spent_cents > 0);
  const total = spent.reduce((sum, c) => sum + c.spent_cents, 0);
  return (
    <section className="card facts shares" aria-labelledby="categories-title">
      <h2 id="categories-title">Gasto por categoría</h2>
      {lines.length === 0 && <p className="fact-body muted">Aún no hay gastos este mes.</p>}
      {/* One category alone is the whole: a bar would say nothing. */}
      {spent.length > 1 && (
        <div className="share-bar" aria-hidden="true">
          {spent.map((c, i) => (
            <i key={c.category} style={{ flexGrow: c.spent_cents, background: colour(i) }} />
          ))}
        </div>
      )}
      {lines.map(({ category, spent_cents: cents }, i) => {
        const cap = caps.get(category) ?? null;
        const over = cap === null ? 0 : Math.max(cents - cap, 0);
        return (
          <details key={category}>
            <summary className="fact">
              <i
                className="swatch"
                style={{ background: cents > 0 ? colour(i) : undefined }}
                aria-hidden="true"
              />
              <span>{category}</span>
              <span className="share">{cents > 0 && percent.format(cents / total)}</span>
              <span className="amount">{formatCents(cents)}</span>
              {cap !== null && (
                <small className={over > 0 ? "over" : undefined}>
                  {over > 0 && `${formatCents(over)} por encima · `}Tope {formatCents(cap)}
                </small>
              )}
            </summary>
            <div className="fact-body">
              <p>{descriptions.get(category)}</p>
              <button type="button" onClick={() => onOpenMovements(category)}>
                Ver sus movimientos
              </button>
            </div>
          </details>
        );
      })}
    </section>
  );
}
