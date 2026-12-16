import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, reader, useWriting, write } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";

type Reconciliation = components["schemas"]["Reconciliation"];
type Account = Reconciliation["accounts"][number];

/** Reconciliation: per bank account, the four checks that square a month, what is missing
 * when it is not squared, the amounts a statement line corrected, each to separate if its
 * join was wrong, and the month to look at (the service starts at last month). */
export function ReconciliationScreen() {
  const [chosen, setChosen] = useState("");
  const [reconciliation, setReconciliation] = useState<Read<Reconciliation>>({ state: "reading" });
  // Bumped after a change, to read the month again.
  const [changes, setChanges] = useState(0);
  // The summary of the last change, or why it could not be done.
  const [outcome, setOutcome] = useState("");
  const busy = useWriting();
  useEffect(() => {
    // A late answer for a month no longer chosen is dropped.
    let current = true;
    setReconciliation({ state: "reading" });
    reader(
      chosen === "" ? "/api/reconciliation" : `/api/reconciliation?month=${chosen}`,
      "No se ha podido leer el Cuadre.",
      (read) => current && setReconciliation(read),
    )();
    return () => {
      current = false;
    };
  }, [chosen, changes]);

  async function separate(id: number) {
    const answer = await write("POST", `/api/movements/${id}/unjoin`, "No se ha podido separar.");
    if (answer === null) return;
    setOutcome("made" in answer ? answer.made.summary : answer.refused);
    setChanges((n) => n + 1);
  }

  return (
    <section className="card" aria-busy={reconciliation.state === "reading"}>
      <h1>Cuadre</h1>
      <label className="entry">
        Mes
        <input
          type="month"
          value={reconciliation.state === "read" ? reconciliation.data.month : chosen}
          onChange={(event) => setChosen(event.currentTarget.value)}
        />
      </label>
      <p role="status">{reconciliation.state === "failed" ? reconciliation.why : outcome}</p>
      {reconciliation.state === "read" &&
        reconciliation.data.accounts.map((account) => (
          <AccountChecks
            key={account.account}
            account={account}
            busy={busy}
            onSeparate={separate}
          />
        ))}
    </section>
  );
}

function AccountChecks({
  account,
  busy,
  onSeparate,
}: {
  account: Account;
  busy: boolean;
  onSeparate: (id: number) => void;
}) {
  const checks = [
    ["No falta ninguna línea", account.no_line_missing],
    ["Toda línea tiene su movimiento", account.every_line_has_movement],
    ["Ningún movimiento sin línea", account.no_movement_without_line],
    ["Los extractos llegan al 5 del mes siguiente", account.uploads_reach_the_5th],
  ] as const;
  return (
    <section className="account" aria-label={account.account}>
      <h2>{account.account}</h2>
      <p role="status">{account.squared ? "Cuadrado" : "Sin cuadrar"}</p>
      <ul className="rows" aria-label={`Comprobaciones de ${account.account}`}>
        {checks.map(([name, passes]) => (
          <li key={name}>
            <span>{name}</span>
            <span className="amount">{passes ? "Sí" : "No"}</span>
          </li>
        ))}
      </ul>
      {account.missing_stretches.length > 0 && (
        <ul className="rows" aria-label={`Tramos que faltan de ${account.account}`}>
          {account.missing_stretches.map((stretch) => (
            <li key={stretch.after + stretch.before}>
              <span className="wide">
                Falta un tramo entre el {day(stretch.after)} y el {day(stretch.before)}
              </span>
            </li>
          ))}
        </ul>
      )}
      {account.lines_without_movement.length > 0 && (
        <>
          <h3>Líneas sin movimiento</h3>
          <ul className="rows" aria-label={`Líneas sin movimiento de ${account.account}`}>
            {account.lines_without_movement.map((line, index) => (
              // Two identical lines may share day, text and amount: the list keeps their order.
              <li key={index}>
                <span className="merchant">{line.text}</span>
                <span className="amount">{formatCents(line.amount_cents)}</span>
                <span className="muted">{day(line.date)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {account.movements_without_line.length > 0 && (
        <>
          <h3>Movimientos sin línea</h3>
          <ul className="rows" aria-label={`Movimientos sin línea de ${account.account}`}>
            {account.movements_without_line.map((movement) => (
              <li key={movement.id}>
                <span className="merchant">{movement.text}</span>
                <span className="amount">{formatCents(movement.amount_cents)}</span>
                <span className="muted">{day(movement.date)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
      {account.corrected_amounts.length > 0 && (
        <>
          <h3>Importes corregidos</h3>
          <ul className="rows" aria-label={`Importes corregidos de ${account.account}`}>
            {account.corrected_amounts.map((movement) => (
              <li key={movement.id}>
                <span className="merchant">{movement.text}</span>
                <span className="amount">{formatCents(movement.amount_cents)}</span>
                <span className="muted wide">
                  {day(movement.date)}: importe corregido, el aviso decía{" "}
                  {formatCents(movement.notice_amount_cents)}
                </span>
                <button type="button" disabled={busy} onClick={() => onSeparate(movement.id)}>
                  Separar
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}

/** '2026-11-05' as '05/11/2026'. */
function day(iso: string): string {
  return iso.split("-").reverse().join("/");
}
