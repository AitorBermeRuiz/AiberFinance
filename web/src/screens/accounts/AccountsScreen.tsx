import "./accounts.css";
import { useState } from "react";
import type { components } from "../../api/schema.ts";
import {
  changedFrom,
  useRead,
  useWriting,
  type Written,
  whileReadAgain,
  write,
} from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";
import { AccountForm } from "./AccountForm.tsx";
import { CardForm } from "./CardForm.tsx";

type Account = components["schemas"]["Account"];
type Card = components["schemas"]["Card"];
type Change = components["schemas"]["Change"];

const CARD_KINDS = { debit: "Débito", credit: "Crédito", virtual: "Virtual" } as const;
const OPENING = { debit: "", credit: "Sin liquidar al empezar", virtual: "Quedaba al empezar" };

/** Each account with its balance and the figures it starts from, the cards that pay from it, and
 * the forms that add or edit them. Every change can be undone from here. */
export function AccountsScreen() {
  const [accounts, readAccounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const [outcome, setOutcome] = useState({ text: "", undo: undefined as number | undefined });
  const [editingAccount, setEditingAccount] = useState<Account | null>(null);
  const [editingCard, setEditingCard] = useState<Card | null>(null);
  const busy = useWriting();

  // Whether the service made the change. Read again after refused ones too. A form that empties
  // once its change is made does so with the status, not after the read: what is typed while the
  // list arrives is kept.
  async function change(
    sent: Promise<Written<Change> | null>,
    { undoable = true, clear = () => {} } = {},
  ) {
    const answer = await sent;
    if (answer === null) return false;
    const made = "made" in answer;
    setOutcome(
      made
        ? { text: answer.made.summary, undo: undoable ? answer.made.change_id : undefined }
        : { text: answer.refused, undo: undefined },
    );
    if (made) clear();
    await whileReadAgain(readAccounts());
    return made;
  }
  const saveAccount = async (fields: components["schemas"]["AccountToAdd"], clear?: () => void) => {
    const made = await change(
      editingAccount === null
        ? write("POST", "/api/accounts", "No se ha podido añadir la cuenta.", fields)
        : write(
            "PATCH",
            `/api/accounts/${editingAccount.id}`,
            "No se ha podido cambiar la cuenta.",
            changedFrom(editingAccount, fields),
          ),
      { clear },
    );
    if (made) setEditingAccount(null);
    return made;
  };
  const addCard = (card: components["schemas"]["NewCard"], clear: () => void) =>
    change(write("POST", "/api/cards", "No se ha podido añadir la tarjeta.", card), { clear });
  const changeCard = async (id: number, patch: components["schemas"]["CardPatch"]) => {
    const made = await change(
      write("PATCH", `/api/cards/${id}`, "No se ha podido cambiar la tarjeta.", patch),
    );
    if (made) setEditingCard(null);
    return made;
  };
  const undo = async (id: number) => {
    // An undo cannot be undone: the owner redoes the change instead.
    await change(write("POST", `/api/changes/${id}/undo`, "No se ha podido deshacer el cambio."), {
      undoable: false,
    });
    setEditingAccount(null);
    setEditingCard(null);
  };

  const list = accounts.state === "read" ? accounts.data.accounts : [];
  return (
    <section aria-busy={accounts.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Tu dinero</p>
          <h1>Cuentas y tarjetas</h1>
          <p className="lede">
            Cada cuenta con su saldo y las tarjetas con las que se paga desde ella.
          </p>
        </div>
      </div>
      <div className="splitview">
        <div>
          <div className="outcome-bar">
            <p role="status">{accounts.state === "failed" ? accounts.why : outcome.text}</p>
            {outcome.undo !== undefined && (
              <WriteButton
                className="link"
                aria-label="Deshacer el último cambio"
                onClick={() => undo(outcome.undo as number)}
              >
                Deshacer
              </WriteButton>
            )}
          </div>
          {list.map((account) => (
            <section key={account.id} className="account-block card" aria-label={account.name}>
              <h2>{account.name}</h2>
              <p className="muted">
                {account.kind === "bank"
                  ? "Cuenta de banco"
                  : account.kind === "cash"
                    ? "Efectivo"
                    : "Inversiones"}
              </p>
              <ul className="rows" aria-label={`Cifras de ${account.name}`}>
                <li>
                  <span>Saldo</span>
                  <span className="amount balance">{formatCents(account.balance_cents)}</span>
                </li>
                <li>
                  <span>Saldo inicial</span>
                  <span className="amount">{formatCents(account.opening_balance_cents)}</span>
                </li>
                <li>
                  <span>Empieza el</span>
                  <span className="amount">{account.start_date}</span>
                </li>
              </ul>
              <button
                type="button"
                className="link"
                aria-label={`Editar ${account.name}`}
                disabled={busy}
                onClick={() => setEditingAccount(account)}
              >
                Editar cuenta
              </button>
              {account.cards.length > 0 && (
                <ul className="rows cards-of-account" aria-label={`Tarjetas de ${account.name}`}>
                  {account.cards.map((card) => (
                    <li key={card.id}>
                      <span className="merchant wide">
                        {card.name} · {CARD_KINDS[card.kind]}
                      </span>
                      <span className="muted wide">
                        {card.last4_set ? "•••• guardadas" : "Sin cifras"} · desde el{" "}
                        {card.start_date}
                        {card.kind !== "debit" &&
                          ` · ${OPENING[card.kind]}: ${formatCents(card.opening_cents)}`}
                      </span>
                      <button
                        type="button"
                        className="link"
                        aria-label={`Editar ${card.name} de ${account.name}`}
                        disabled={busy}
                        onClick={() => setEditingCard(card)}
                      >
                        Editar tarjeta
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
        {accounts.state === "read" && (
          <div>
            <AccountForm
              // A new form for each account chosen, filled with it.
              key={`account-${editingAccount?.id ?? "new"}`}
              account={editingAccount}
              onSave={saveAccount}
              onCancel={() => setEditingAccount(null)}
              onProblem={(text) => setOutcome({ text, undo: undefined })}
            />
            <CardForm
              key={`card-${editingCard?.id ?? "new"}`}
              card={editingCard}
              accounts={list}
              onAdd={addCard}
              onChange={changeCard}
              onCancel={() => setEditingCard(null)}
              onProblem={(text) => setOutcome({ text, undo: undefined })}
            />
          </div>
        )}
      </div>
    </section>
  );
}
