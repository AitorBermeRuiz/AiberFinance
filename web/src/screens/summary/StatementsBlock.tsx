import type { components } from "../../api/schema.ts";
import { useRead } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";

type Summary = components["schemas"]["Summary"];
type Checked = { name: string; squared: boolean; lines: number; movements: number };

/** 'YYYY-MM-DD' as 'D/M', the way the bank's figures are dated. */
const dayAndMonth = (day: string) => `${Number(day.slice(8))}/${Number(day.slice(5, 7))}`;

/** Does this match the bank? The bank's balance first, opened to what is unsettled and the
 * system's balance; then whether the month is squared and how far the statements reach,
 * opened to what each account and card lacks. What is left to review is kept apart. */
export function StatementsBlock({
  summary,
  onOpenReconciliation,
}: {
  summary: Summary;
  onOpenReconciliation: (month: string) => void;
}) {
  const { reconciliation } = summary;
  const [inbox] = useRead("/api/inbox", "No se ha podido leer la Bandeja.");
  const checked: Checked[] = [
    ...reconciliation.accounts.map((a) => ({
      name: a.account,
      squared: a.squared,
      lines: a.lines_without_movement.length,
      movements: a.movements_without_line.length,
    })),
    ...reconciliation.cards.map((c) => ({
      name: c.card,
      squared: c.squared,
      lines: c.lines_without_movement.length,
      movements: c.movements_without_line.length,
    })),
  ];
  return (
    <>
      {summary.balance_equations
        .filter((equation) => equation.bank_balance_cents !== null)
        .map((equation) => (
          <section
            key={equation.account}
            className="card"
            aria-label={`Saldo de ${equation.account}`}
          >
            <p className="eyebrow">{equation.account}</p>
            <details>
              <summary>
                En el banco <strong>{formatCents(equation.bank_balance_cents ?? 0)}</strong>
              </summary>
              <ul className="rows" aria-label={`Saldo entero de ${equation.account}`}>
                <li>
                  <span>Sin liquidar</span>
                  <span className="amount">{formatCents(equation.unsettled_cents)}</span>
                </li>
                <li>
                  <span>Saldo del sistema</span>
                  <span className="amount">{formatCents(equation.system_balance_cents)}</span>
                </li>
              </ul>
            </details>
          </section>
        ))}
      <section className="card" aria-label="Cuadre con el banco">
        <details>
          <summary>
            {summary.squared ? "Cuadrado" : "Sin cuadrar"}
            {summary.statements_until &&
              ` · extractos hasta el ${dayAndMonth(summary.statements_until)}`}
          </summary>
          <ul className="rows" aria-label="Qué falta por cuenta y tarjeta">
            {checked.map((c) => (
              <li key={c.name}>
                <span>
                  {c.name}: {c.squared ? "cuadra" : "no cuadra"}
                </span>
                <span className="amount">
                  {c.lines} líneas sin movimiento · {c.movements} movimientos sin línea
                </span>
              </li>
            ))}
          </ul>
          <button type="button" onClick={() => onOpenReconciliation(reconciliation.month)}>
            Ver el detalle en el Cuadre
          </button>
        </details>
        {inbox.state === "read" && (
          <p className="apart">Por revisar, aparte del cuadre: {inbox.data.count}</p>
        )}
      </section>
    </>
  );
}
