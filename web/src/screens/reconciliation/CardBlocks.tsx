import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Reconciliation = components["schemas"]["Reconciliation"];
type Card = Reconciliation["cards"][number];
type Equation = Reconciliation["balance_equations"][number];

const yesNo = (passes: boolean) => (passes ? "Sí" : "No");

/** A credit card: the checks that square it (its lines sum its file's total), what is
 * unsettled against what the bank's file says, and what is missing when it is not squared. */
export function CardChecks({ card }: { card: Card }) {
  const checks = [
    ["Las líneas suman el total del fichero", card.lines_sum_the_file_total],
    ["Toda línea tiene su movimiento", card.every_line_has_movement],
    ["Ningún movimiento sin línea", card.no_movement_without_line],
    ["Los extractos llegan al 5 del mes siguiente", card.uploads_reach_the_5th],
  ] as const;
  return (
    <section className="account card" aria-label={card.card}>
      <h2>{card.card}</h2>
      <p role="status">{card.squared ? "Cuadrada" : "Sin cuadrar"}</p>
      <ul className="rows" aria-label={`Comprobaciones de ${card.card}`}>
        {checks.map(([name, passes]) => (
          <li key={name}>
            <span>{name}</span>
            <span className={passes ? "amount yes" : "amount"}>{yesNo(passes)}</span>
          </li>
        ))}
        <li>
          <span>Sin liquidar</span>
          <span className="amount">{formatCents(card.unsettled_cents)}</span>
        </li>
        <li>
          <span>Coincide con el límite menos el disponible del fichero</span>
          <span className="amount">
            {card.unsettled_matches_the_file === null
              ? "—"
              : yesNo(card.unsettled_matches_the_file)}
          </span>
        </li>
      </ul>
      {card.lines_without_movement.length > 0 && (
        <>
          <h3>Líneas sin movimiento</h3>
          <ul className="rows" aria-label={`Líneas sin movimiento de ${card.card}`}>
            {card.lines_without_movement.map((line) => (
              <li key={line.id}>
                <span className="merchant">{line.text}</span>
                <span className="amount">{formatCents(line.amount_cents)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {card.movements_without_line.length > 0 && (
        <>
          <h3>Movimientos sin línea</h3>
          <ul className="rows" aria-label={`Movimientos sin línea de ${card.card}`}>
            {card.movements_without_line.map((movement) => (
              <li key={movement.id}>
                <span className="merchant">{movement.text}</span>
                <span className="amount">{formatCents(movement.amount_cents)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

/** Why the system's balance is not the bank's: bank balance - unsettled + what is left on the
 * virtual card = system balance. */
export function BalanceEquationBlock({ equation }: { equation: Equation }) {
  const name = `Saldo entero de ${equation.account}`;
  const rows = [
    ["Saldo del banco", equation.bank_balance_cents],
    ["Menos lo sin liquidar", equation.unsettled_cents],
    ["Más lo que queda en la tarjeta virtual", equation.left_cents],
    ["Saldo del sistema", equation.system_balance_cents],
  ] as const;
  return (
    <section className="account card" aria-label={name}>
      <h2>{name}</h2>
      <p role="status">{equation.holds ? "La cuenta sale" : "La cuenta no sale"}</p>
      <ul className="rows" aria-label={`Cuenta de ${equation.account}`}>
        {rows.map(([label, cents]) => (
          <li key={label}>
            <span>{label}</span>
            <span className="amount">{cents === null ? "—" : formatCents(cents)}</span>
          </li>
        ))}
        <li>
          <span className="muted">
            Tarjeta virtual: cargado {formatCents(equation.loaded_cents)}
            {equation.returned_cents > 0 &&
              `, devuelto a la cuenta ${formatCents(equation.returned_cents)}`}
            , gastado {formatCents(equation.spent_cents)}
          </span>
        </li>
      </ul>
    </section>
  );
}
