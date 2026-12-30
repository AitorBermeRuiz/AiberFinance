import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { shortDay } from "../../format/day.ts";

type Summary = components["schemas"]["Summary"];

/** Does this match the bank? Each account's balance there, opened to what is unsettled and the
 * system's balance; then whether the month is squared, how far the statements reach and how much
 * is missing, which leads to the Cuadre of that month. */
export function BankBlock({
  summary,
  onOpenReconciliation,
}: {
  summary: Summary;
  onOpenReconciliation: (month: string) => void;
}) {
  const { reconciliation, statements_until: until } = summary;
  const checked = [...reconciliation.accounts, ...reconciliation.cards];
  const movements = checked.reduce((sum, c) => sum + c.movements_without_line.length, 0);
  const lines = checked.reduce((sum, c) => sum + c.lines_without_movement.length, 0);
  return (
    <section className="card facts" aria-labelledby="bank-title">
      <h2 id="bank-title">En el banco</h2>
      {summary.balance_equations
        .filter((equation) => equation.bank_balance_cents !== null)
        .map((equation) => (
          <details key={equation.account}>
            <summary className="fact">
              <span>{equation.account}</span>
              <span className="amount">{formatCents(equation.bank_balance_cents ?? 0)}</span>
            </summary>
            <div className="fact-body">
              <ul aria-label={`Saldo entero de ${equation.account}`}>
                <li>
                  Sin liquidar{" "}
                  <span className="amount">{formatCents(equation.unsettled_cents)}</span>
                </li>
                <li>
                  Saldo del sistema{" "}
                  <span className="amount">{formatCents(equation.system_balance_cents)}</span>
                </li>
              </ul>
            </div>
          </details>
        ))}
      <button
        type="button"
        className="fact leads"
        onClick={() => onOpenReconciliation(reconciliation.month)}
      >
        <span>{summary.squared ? "Cuadrado" : "Sin cuadrar"}</span>
        <small>
          {until === null ? "Aún no hay extractos" : `Extractos hasta el ${shortDay(until)}`}
        </small>
        {movements > 0 && (
          <small>
            {movements} {movements === 1 ? "movimiento" : "movimientos"} sin línea
          </small>
        )}
        {lines > 0 && (
          <small>
            {lines} {lines === 1 ? "línea" : "líneas"} sin movimiento
          </small>
        )}
      </button>
    </section>
  );
}
