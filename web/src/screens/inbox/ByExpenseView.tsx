import { Fragment, type ReactNode } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";
import { lacksExpense } from "./lacksExpense.ts";

type Inbox = components["schemas"]["Inbox"];
type Movement = components["schemas"]["Movement"];

/** The Inbox by expense: first the payments that wait for the owner to choose theirs, then each
 * expense with the payments proposed for it under it and what it has left, then the other movements
 * no expense holds. One flat list, so a row is found by what it says wherever it sits. renderRow
 * draws a pending movement; under: it sits below its expense. */
export function ByExpenseView({
  inbox,
  renderRow,
}: {
  inbox: Inbox;
  renderRow: (movement: Movement, under: boolean) => ReactNode;
}) {
  return (
    <ul className="rows" aria-label="Por revisar">
      {inbox.others.filter(lacksExpense).map((payment) => renderRow(payment, false))}
      {inbox.by_expense.map(({ expense, payments }) => (
        <Fragment key={expense.id}>
          {expense.status === "pending" ? (
            renderRow(expense, false)
          ) : (
            <ConfirmedExpense expense={expense} />
          )}
          {payments.map((payment) => renderRow(payment, true))}
          {payments.length > 0 && expense.remaining_cents !== null && (
            <li className="under left muted">
              <span>Le quedan por devolver</span>
              <span className="amount">{formatCents(expense.remaining_cents)}</span>
            </li>
          )}
        </Fragment>
      ))}
      {inbox.others
        .filter((movement) => !lacksExpense(movement))
        .map((movement) => renderRow(movement, false))}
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
