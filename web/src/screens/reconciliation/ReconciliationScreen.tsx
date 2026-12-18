import "./reconciliation.css";
import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, reader, useRead, useWriting, type Written, write } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";
import { BalanceEquationBlock, CardChecks } from "./CardBlocks.tsx";

type Reconciliation = components["schemas"]["Reconciliation"];
type Account = Reconciliation["accounts"][number];
type Unmatched = Account["movements_without_line"][number];
type Change = components["schemas"]["Change"];
type Sent = Promise<Written<Change> | null>;

/** Reconciliation: per bank account, the four checks that square a month, what is missing
 * when it is not squared, the amounts a statement line corrected, each to separate if its
 * join was wrong, the choices for a movement still without a line five days after the
 * statement reached it, each credit card's checks, the balance equation of each account with
 * such cards, and the month to look at (the service starts at last month). */
export function ReconciliationScreen({ initialMonth = "" }: { initialMonth?: string }) {
  const [chosen, setChosen] = useState(initialMonth);
  const [reconciliation, setReconciliation] = useState<Read<Reconciliation>>({ state: "reading" });
  // Bumped after a change, to read the month again.
  const [changes, setChanges] = useState(0);
  // The summary of the last change, or why it could not be done.
  const [outcome, setOutcome] = useState("");
  const busy = useWriting();
  // Never shown failed: without them the owner can still do everything but move one.
  const [accounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const names = accounts.state === "read" ? accounts.data.accounts.map((a) => a.name) : [];
  useEffect(() => {
    // A late answer for a month no longer chosen is dropped.
    let current = true;
    reader(
      chosen === "" ? "/api/reconciliation" : `/api/reconciliation?month=${chosen}`,
      "No se ha podido leer el Cuadre.",
      (read) => current && setReconciliation(read),
    )();
    return () => {
      current = false;
    };
  }, [chosen, changes]);

  async function change(sent: Sent) {
    const answer = await sent;
    if (answer === null) return;
    setOutcome("made" in answer ? answer.made.summary : answer.refused);
    setChanges((n) => n + 1);
  }

  return (
    <section aria-busy={reconciliation.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Extractos bancarios</p>
          <h1>Cuadre</h1>
          <p className="lede">Comprueba que los movimientos y los extractos coinciden.</p>
        </div>
        <label>
          Mes
          <input
            type="month"
            value={reconciliation.state === "read" ? reconciliation.data.month : chosen}
            onChange={(event) => {
              // Another month blanks the screen until it is read; a change keeps it shown.
              setReconciliation({ state: "reading" });
              setChosen(event.currentTarget.value);
            }}
          />
        </label>
      </div>
      <p role="status">{reconciliation.state === "failed" ? reconciliation.why : outcome}</p>
      {reconciliation.state === "read" && (
        // The bank accounts on the left; the credit cards and the balances they explain on the right.
        <div className="splitview">
          <div>
            {reconciliation.data.accounts.map((account) => (
              <AccountChecks
                key={account.account}
                account={account}
                accounts={names}
                busy={busy}
                onChange={change}
              />
            ))}
          </div>
          <div>
            {reconciliation.data.cards.map((card) => (
              <CardChecks key={card.card} card={card} />
            ))}
            {reconciliation.data.balance_equations.map((equation) => (
              <BalanceEquationBlock key={equation.account} equation={equation} />
            ))}
          </div>
        </div>
      )}
    </section>
  );
}

function AccountChecks({
  account,
  accounts,
  busy,
  onChange,
}: {
  account: Account;
  accounts: string[];
  busy: boolean;
  onChange: (sent: Sent) => void;
}) {
  const checks = [
    ["No falta ninguna línea", account.no_line_missing],
    ["Toda línea tiene su movimiento", account.every_line_has_movement],
    ["Ningún movimiento sin línea", account.no_movement_without_line],
    ["Los extractos llegan al 5 del mes siguiente", account.uploads_reach_the_5th],
  ] as const;
  return (
    <section className="account card" aria-label={account.account}>
      <h2>{account.account}</h2>
      <p role="status">{account.squared ? "Cuadrado" : "Sin cuadrar"}</p>
      <ul className="rows" aria-label={`Comprobaciones de ${account.account}`}>
        {checks.map(([name, passes]) => (
          <li key={name}>
            <span>{name}</span>
            <span className={passes ? "amount yes" : "amount"}>{passes ? "Sí" : "No"}</span>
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
                {(["settlement", "topup"] as const).map((kind) => (
                  <button
                    key={kind}
                    type="button"
                    disabled={busy}
                    onClick={() =>
                      onChange(
                        write(
                          "PUT",
                          `/api/statement-lines/${line.id}/kind`,
                          "No se ha podido marcar.",
                          {
                            kind,
                          },
                        ),
                      )
                    }
                  >
                    {kind === "settlement"
                      ? "Es una liquidación"
                      : "Es una carga de la tarjeta virtual"}
                  </button>
                ))}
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
                {movement.flagged && (
                  <Choices
                    movement={movement}
                    others={accounts.filter((name) => name !== account.account)}
                    busy={busy}
                    onChange={onChange}
                  />
                )}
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
                <button
                  type="button"
                  disabled={busy}
                  onClick={() =>
                    onChange(
                      write(
                        "POST",
                        `/api/movements/${movement.id}/unjoin`,
                        "No se ha podido separar.",
                      ),
                    )
                  }
                >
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

/** What the owner decides for a movement still without a line five days after the statement
 * reached its date: it did not exist, it is one of the lines near it, or it is another
 * account's. */
function Choices({
  movement,
  others,
  busy,
  onChange,
}: {
  movement: Unmatched;
  others: string[];
  busy: boolean;
  onChange: (sent: Sent) => void;
}) {
  const [picked, setLine] = useState(movement.lines_to_join[0]?.id);
  const [pickedAccount, setAccount] = useState(others[0]);
  // What was picked, while it is still a choice: another row may have joined that line, and
  // the accounts may arrive after the first render.
  const line = movement.lines_to_join.some((c) => c.id === picked)
    ? picked
    : movement.lines_to_join[0]?.id;
  const account =
    pickedAccount !== undefined && others.includes(pickedAccount) ? pickedAccount : others[0];
  const id = movement.id;
  return (
    <fieldset className="actions wide">
      <legend className="muted">Sin línea cinco días después del extracto</legend>
      <button
        type="button"
        disabled={busy}
        onClick={() => onChange(write("DELETE", `/api/movements/${id}`, "No se ha podido borrar."))}
      >
        No existió
      </button>
      {line !== undefined && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            onChange(
              write("POST", `/api/movements/${id}/join`, "No se ha podido juntar.", {
                line_id: line,
              }),
            );
          }}
        >
          <label>
            Línea
            <select value={line} onChange={(event) => setLine(Number(event.currentTarget.value))}>
              {movement.lines_to_join.map((candidate) => (
                <option key={candidate.id} value={candidate.id}>
                  {day(candidate.date)} {candidate.text} {formatCents(candidate.amount_cents)}
                </option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={busy}>
            Juntar
          </button>
        </form>
      )}
      {account !== undefined && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            onChange(
              write("PUT", `/api/movements/${id}/account`, "No se ha podido mover.", {
                account,
              }),
            );
          }}
        >
          <label>
            Otra cuenta
            <select value={account} onChange={(event) => setAccount(event.currentTarget.value)}>
              {others.map((other) => (
                <option key={other}>{other}</option>
              ))}
            </select>
          </label>
          <button type="submit" disabled={busy}>
            Mover
          </button>
        </form>
      )}
    </fieldset>
  );
}

/** '2026-11-05' as '05/11/2026'. */
function day(iso: string): string {
  return iso.split("-").reverse().join("/");
}
