import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Budget = components["schemas"]["Budget"];

type BudgetRead = { state: "reading" } | { state: "failed" } | { state: "read"; budget: Budget };

const monthName = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });

/** The Month view: what each expense category has spent this month. */
export function BudgetScreen() {
  const [read, setRead] = useState<BudgetRead>({ state: "reading" });

  useEffect(() => {
    // No month: the service says which month is this one, on its own clock.
    fetch("/api/budget")
      .then((response) => {
        if (!response.ok) throw new Error(`GET /api/budget answered ${response.status}`);
        return response.json() as Promise<Budget>;
      })
      .then(
        (budget) => setRead({ state: "read", budget }),
        () => setRead({ state: "failed" }),
      );
  }, []);

  return (
    <section className="card" aria-busy={read.state === "reading"}>
      <h1>Presupuesto</h1>
      <p className="muted" role="status">
        {describe(read)}
      </p>
      {read.state === "read" && (
        <ul className="rows">
          {read.budget.categories.map((row) => (
            <li key={row.category}>
              <span>{row.category}</span>
              <span className="amount">{formatCents(row.spent_cents)}</span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function describe(read: BudgetRead): string {
  switch (read.state) {
    case "reading":
      return "Leyendo…";
    case "failed":
      return "No se ha podido leer el Presupuesto.";
    case "read":
      // Noon, so no time zone moves the first of the month into the month before.
      return `Gastado en ${monthName.format(new Date(`${read.budget.month}-01T12:00`))}`;
  }
}
