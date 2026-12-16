import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, reader, useWriting, write } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { BalanceEquationBlock, CardChecks } from "./CardBlocks.tsx";

type Reconciliation = components["schemas"]["Reconciliation"];
type Account = Reconciliation["accounts"][number];

/** Reconciliation: per bank account, the four checks that square a month, what is missing
 * when it is not squared, and the month to look at (the service starts at last month). */
export function ReconciliationScreen() {
  const [chosen, setChosen] = useState("");
  const [reconciliation, setReconciliation] = useState<Read<Reconciliation>>({ state: "reading" });
  const [reads, setReads] = useState(0); // a change asks for the month to be read again
  const [refused, setRefused] = useState("");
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
  }, [chosen, reads]);

  async function mark(id: number, kind: "settlement" | "topup") {
    const answer = await write(
      "PUT",
      `/api/statement-lines/${id}/kind`,
      "No se ha podido marcar.",
      {
        kind,
      },
    );
    if (answer === null) return;
    setRefused("refused" in answer ? answer.refused : "");
    setReads(reads + 1);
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
      {reconciliation.state === "failed" && <p role="status">{reconciliation.why}</p>}
      {refused !== "" && <p role="status">{refused}</p>}
      {reconciliation.state === "read" &&
        reconciliation.data.accounts.map((account) => (
          <AccountChecks key={account.account} account={account} mark={mark} />
        ))}
      {reconciliation.state === "read" &&
        reconciliation.data.cards.map((card) => <CardChecks key={card.card} card={card} />)}
      {reconciliation.state === "read" &&
        reconciliation.data.balance_equations.map((equation) => (
          <BalanceEquationBlock key={equation.account} equation={equation} />
        ))}
    </section>
  );
}

function AccountChecks({
  account,
  mark,
}: {
  account: Account;
  mark: (id: number, kind: "settlement" | "topup") => void;
}) {
  const writing = useWriting();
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
                {/* A wording the service does not know: the owner says what the line is. */}
                <button
                  type="button"
                  disabled={writing}
                  onClick={() => mark(line.id, "settlement")}
                >
                  Es una liquidación
                </button>
                <button type="button" disabled={writing} onClick={() => mark(line.id, "topup")}>
                  Es una carga de la tarjeta virtual
                </button>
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
    </section>
  );
}

/** '2026-11-05' as '05/11/2026'. */
function day(iso: string): string {
  return iso.split("-").reverse().join("/");
}
