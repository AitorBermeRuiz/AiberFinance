import "./summary.css";
import { useState } from "react";
import { useRead } from "../../api/service.ts";
import { spanishMonth } from "../../format/month.ts";
import { RentNotCollected } from "../piso/RentNotCollected.tsx";
import { BankBlock } from "./BankBlock.tsx";
import { InAndOut } from "./InAndOut.tsx";
import { MonthSpent } from "./MonthSpent.tsx";
import { SpendingByCategory } from "./SpendingByCategory.tsx";
import { YearBlock } from "./YearBlock.tsx";

/** The start screen: how this month goes, first against its budget and then in detail. */
export function SummaryScreen({
  pending,
  onOpenInbox,
  onOpenMovements,
  onOpenReconciliation,
}: {
  /** The Bandeja's number, or null while it is not known. */
  pending: number | null;
  onOpenInbox: () => void;
  onOpenMovements: (month: string, category: string) => void;
  onOpenReconciliation: (month: string) => void;
}) {
  // No month: the service says which month is this one, on its own clock.
  const [summary, readSummary] = useRead("/api/summary", "No se ha podido leer el Resumen.");
  const [budget, readBudget] = useRead("/api/budget", "No se ha podido leer el presupuesto.");
  // Both at once, so nothing moves when the second one arrives.
  const reading = summary.state === "reading" || budget.state === "reading";
  // Read as the month changes, one may be of the month before.
  const caps =
    summary.state === "read" && budget.state === "read" && budget.data.month === summary.data.month
      ? budget.data
      : null;

  return (
    <section aria-busy={reading}>
      <div className="page-heading summary-heading">
        <h1>Resumen</h1>
        {summary.state === "read" && <p className="muted">{spanishMonth(summary.data.month)}</p>}
      </div>
      {summary.state === "failed" ? (
        <Failed why={summary.why} onRetry={() => Promise.all([readSummary(), readBudget()])} />
      ) : reading ? (
        <div className="splitview placeholders" role="status" aria-label="Leyendo…">
          <div />
          <div />
        </div>
      ) : (
        <>
          {summary.data.rent_not_collected && <RentNotCollected month={summary.data.month} />}
          <div className="splitview summary-grid">
            <div>
              <MonthSpent
                summary={summary.data}
                personal={caps?.personal ?? null}
                budgetProblem={budget.state === "failed" ? budget.why : ""}
                onRetryBudget={readBudget}
                pending={pending}
                onOpenInbox={onOpenInbox}
              />
            </div>
            <div>
              <InAndOut summary={summary.data} />
              <SpendingByCategory
                categories={summary.data.categories}
                budget={caps}
                onOpenMovements={(category) => onOpenMovements(summary.data.month, category)}
              />
              <BankBlock summary={summary.data} onOpenReconciliation={onOpenReconciliation} />
            </div>
            <div>
              <YearBlock summary={summary.data} />
              <HowItCounts />
            </div>
          </div>
        </>
      )}
    </section>
  );
}

function Failed({ why, onRetry }: { why: string; onRetry: () => Promise<unknown> }) {
  const [retrying, setRetrying] = useState(false);
  return (
    <div className="card failed">
      <p role="status">{why}</p>
      <p className="muted">El resto de la aplicación sigue en su sitio.</p>
      <button
        type="button"
        className="primary"
        disabled={retrying}
        onClick={async () => {
          setRetrying(true);
          await onRetry();
          setRetrying(false);
        }}
      >
        Volver a intentarlo
      </button>
    </div>
  );
}

/** What the figures count and what they leave out, for when one surprises. */
function HowItCounts() {
  return (
    <section className="card facts" aria-label="Cómo se cuentan estas cifras">
      <details>
        <summary className="fact">
          <span>Cómo se cuentan estas cifras</span>
        </summary>
        <div className="fact-body muted">
          <p>Lo pendiente cuenta como está propuesto, hasta que lo revisas.</p>
          <p>El mes en curso es provisional y no se compara como un mes cerrado.</p>
          <p>Cada gasto va en su fecha, y un reembolso resta en la categoría que devuelve.</p>
          <p>Los traspasos entre tus cuentas no son ingresos ni gastos.</p>
          <p>El piso cuenta por su resultado: cobrado menos pagado.</p>
        </div>
      </details>
    </section>
  );
}
