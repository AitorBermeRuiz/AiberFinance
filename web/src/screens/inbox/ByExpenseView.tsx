import { Fragment, type ReactNode } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Inbox = components["schemas"]["Inbox"];
type Movement = components["schemas"]["Movement"];

/** The Inbox by expense: each expense with the payments proposed for it under it and what it
 * has left, then the movements no expense holds. One flat list, so a row is found by what it
 * says wherever it sits. renderRow draws a pending movement; under: it sits below its expense. */
export function ByExpenseView({
  inbox,
  renderRow,
}: {
  inbox: Inbox;
  renderRow: (movement: Movement, under: boolean) => ReactNode;
}) {
  // Each row's key is its movement's, wherever it sits, so a form open in it stays when a new read
  // puts it under another expense. A payment for several expenses is drawn under each.
  const drawn = new Set<number>();
  const row = (movement: Movement, expense?: Movement) => {
    const isFirst = !drawn.has(movement.id);
    drawn.add(movement.id);
    return (
      <Fragment key={isFirst ? movement.id : `${movement.id} under ${expense?.id}`}>
        {renderRow(movement, expense !== undefined)}
      </Fragment>
    );
  };
  return (
    <ul className="rows" aria-label="Por revisar">
      {[
        ...inbox.by_expense.flatMap(({ expense, payments }) => [
          expense.status === "pending" ? (
            row(expense)
          ) : (
            <ConfirmedExpense key={`confirmed ${expense.id}`} expense={expense} />
          ),
          ...payments.map((payment) => row(payment, expense)),
          payments.length > 0 && expense.remaining_cents !== null && (
            <li key={`left ${expense.id}`} className="under left muted">
              <span>Le quedan por devolver</span>
              <span className="amount">{formatCents(expense.remaining_cents)}</span>
            </li>
          ),
        ]),
        ...inbox.others.map((movement) => row(movement)),
      ]}
    </ul>
  );
}

/** An expense already confirmed, shown only as the head of the payments that wait for it. */
function ConfirmedExpense({ expense }: { expense: Movement }) {
  return (
    <li>
      <span className="merchant">
        {expense.display_name ?? expense.merchant ?? expense.memo ?? "Sin comercio"}
      </span>
      <span className="amount">{formatCents(expense.amount_cents)}</span>
      <span className="muted">{expense.date}</span>
      <span className="muted">Gasto ya confirmado</span>
    </li>
  );
}
