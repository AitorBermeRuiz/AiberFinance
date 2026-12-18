import "./recurring.css";
import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useWriting, whileReadAgain, write } from "../../api/service.ts";
import { formatCents, parseCents } from "../../format/cents.ts";

type Payment = components["schemas"]["RecurringPayment"];
type NewRecurring = components["schemas"]["NewRecurring"];

const monthName = new Intl.DateTimeFormat("es-ES", { month: "long", year: "numeric" });
const monthOnly = new Intl.DateTimeFormat("es-ES", { month: "long" });
const MONTHS = Array.from({ length: 12 }, (_, index) => monthOnly.format(new Date(2026, index, 1)));

/** What is still to go out this month: each recurring payment by day with its state, the
 * monthly totals split personal and flat, the yearly payments apart, and the form that adds one. */
export function RecurringScreen() {
  const [recurring, readRecurring] = useRead(
    "/api/recurring",
    "No se han podido leer los pagos recurrentes.",
  );
  const [categories] = useRead("/api/categories", "No se han podido leer las categorías.");
  const [accounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const [outcome, setOutcome] = useState("");
  // The change the last answer made, while it can be undone (an undo cannot).
  const [undo, setUndo] = useState<number | undefined>();
  const busy = useWriting();
  const [adding, setAdding] = useState(false);

  async function add(payment: NewRecurring) {
    const answer = await write(
      "POST",
      "/api/recurring",
      "No se ha podido añadir el pago.",
      payment,
    );
    if (answer === null) return false;
    setOutcome("made" in answer ? answer.made.summary : answer.refused);
    setUndo("made" in answer ? answer.made.change_id : undefined);
    // After every change, refused ones too: only the service knows what is expected now.
    await whileReadAgain(readRecurring());
    if ("made" in answer) setAdding(false);
    return "made" in answer;
  }

  async function stop(payment: Payment, month: string) {
    const answer = await write(
      "POST",
      `/api/recurring/${payment.id}/stop`,
      "No se ha podido dejar de esperar el pago.",
      { month },
    );
    if (answer === null) return;
    setOutcome("made" in answer ? answer.made.summary : answer.refused);
    setUndo("made" in answer ? answer.made.change_id : undefined);
    await whileReadAgain(readRecurring());
  }

  async function undoLast(changeId: number) {
    const answer = await write(
      "POST",
      `/api/changes/${changeId}/undo`,
      "No se ha podido deshacer.",
    );
    if (answer === null) return;
    setOutcome("made" in answer ? answer.made.summary : answer.refused);
    setUndo(undefined);
    await whileReadAgain(readRecurring());
  }

  return (
    <section aria-busy={recurring.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Lo que falta por salir</p>
          <h1>Recurrentes</h1>
          <p className="lede">Los pagos que se repiten, mes a mes, y cuáles han llegado ya.</p>
        </div>
        {recurring.state === "read" && (
          <p className="period">{monthName.format(new Date(`${recurring.data.month}-01T12:00`))}</p>
        )}
      </div>
      <div className="splitview">
        <section className="card">
          <div className="outcome">
            <p role="status">
              {recurring.state === "failed"
                ? recurring.why
                : categories.state === "failed"
                  ? categories.why
                  : accounts.state === "failed"
                    ? accounts.why
                    : outcome}
            </p>
            {undo !== undefined && (
              <button
                type="button"
                className="link"
                aria-label="Deshacer el último cambio"
                disabled={busy}
                onClick={() => undoLast(undo)}
              >
                Deshacer
              </button>
            )}
            <button
              type="button"
              className="primary"
              aria-label="Añadir pago recurrente"
              aria-expanded={adding}
              onClick={() => setAdding(!adding)}
            >
              + Añadir pago
            </button>
          </div>
          {recurring.state === "read" && (
            <>
              <ul className="rows recurring" aria-label="Pagos recurrentes">
                {recurring.data.payments.map((payment) => (
                  <PaymentRow
                    key={payment.id}
                    payment={payment}
                    month={recurring.data.month}
                    onStop={() => stop(payment, recurring.data.month)}
                  />
                ))}
              </ul>
              {recurring.data.payments.length === 0 && (
                <p className="muted">Ningún pago se repite este mes.</p>
              )}
              <p className="totals">
                <span>
                  Personal <b>{formatCents(recurring.data.totals.personal_cents)}</b>
                </span>
                <span>
                  Piso <b>{formatCents(recurring.data.totals.flat_cents)}</b>
                </span>
              </p>
              {recurring.data.yearly.length > 0 && (
                <>
                  <h2>Cada año</h2>
                  <ul className="rows recurring" aria-label="Cada año">
                    {recurring.data.yearly.map((payment) => (
                      <PaymentRow
                        key={payment.id}
                        payment={payment}
                        month={recurring.data.month}
                        onStop={() => stop(payment, recurring.data.month)}
                      />
                    ))}
                  </ul>
                </>
              )}
            </>
          )}
        </section>
        {adding && categories.state === "read" && accounts.state === "read" && (
          <PaymentForm
            categories={categories.data.categories
              .filter((category) => category.kind === "expense")
              .map((category) => category.name)}
            accounts={accounts.data.accounts.map((account) => account.name)}
            onAdd={add}
            onProblem={setOutcome}
          />
        )}
      </div>
    </section>
  );
}

function PaymentRow({
  payment,
  month,
  onStop,
}: {
  payment: Payment;
  month: string;
  onStop: () => void;
}) {
  const monthIndex = Number(month.slice(5)) - 1;
  const missed = payment.status === "missed";
  return (
    <li className={missed ? "missed" : undefined}>
      <span className="merchant">{payment.display_name}</span>
      <span className="amount">{formatCents(payment.amount_cents)}</span>
      <span className="muted">
        {payment.frequency === "yearly" && payment.month !== null
          ? `${MONTHS[payment.month - 1]}, día ${payment.day}`
          : `Día ${payment.day}`}
      </span>
      <span className="muted">{payment.category}</span>
      <span className={missed ? "missed-chip" : "muted"}>
        {payment.status === "arrived"
          ? `Llegó el ${payment.arrival_day}${
              payment.previous_amount_cents === null || payment.previous_amount_cents === undefined
                ? ""
                : ` · antes ${formatCents(payment.previous_amount_cents)}`
            }`
          : payment.status === "expected"
            ? payment.announced
              ? `Anunciado por el banco · día ${payment.day} · ${formatCents(payment.amount_cents)}`
              : "Esperado"
            : missed
              ? `No llegó en ${monthOnly.format(new Date(2026, monthIndex, 1))}`
              : ""}
      </span>
      <button
        type="button"
        className={missed ? "primary" : undefined}
        aria-label={`Ya no lo pago ${payment.display_name}`}
        onClick={onStop}
      >
        Ya no lo pago
      </button>
    </li>
  );
}

/** A payment the system has not seen yet. Refused, it keeps what was typed. */
function PaymentForm({
  categories,
  accounts,
  onAdd,
  onProblem,
}: {
  categories: string[];
  accounts: string[];
  onAdd: (payment: NewRecurring) => Promise<boolean>;
  onProblem: (text: string) => void;
}) {
  const [fields, setFields] = useState({
    match_text: "",
    display_name: "",
    amount: "",
    frequency: "monthly" as NewRecurring["frequency"],
    month: "1",
    day: "1",
    category: categories[0] ?? "",
    account: accounts[0] ?? "",
  });
  const set = (changed: Partial<typeof fields>) => setFields((now) => ({ ...now, ...changed }));
  const busy = useWriting();

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cents = parseCents(fields.amount);
    if (cents === null || cents === 0) {
      onProblem("Escribe el importe en euros, como 12,40, mayor que cero.");
      return;
    }
    await onAdd({
      match_text: fields.match_text,
      display_name: fields.display_name || null,
      amount_cents: cents,
      frequency: fields.frequency,
      month: fields.frequency === "yearly" ? Number(fields.month) : null,
      day: Number(fields.day),
      category: fields.category,
      account: fields.account,
    });
  }

  return (
    <form className="entry card" aria-label="Nuevo pago recurrente" onSubmit={send}>
      <h2>Nuevo pago recurrente</h2>
      <label>
        Texto del cargo
        <input
          name="match_text"
          required
          value={fields.match_text}
          onChange={(event) => set({ match_text: event.currentTarget.value })}
        />
      </label>
      <label>
        Nombre a mostrar
        <input
          name="display_name"
          placeholder="Opcional"
          value={fields.display_name}
          onChange={(event) => set({ display_name: event.currentTarget.value })}
        />
      </label>
      <label>
        Importe
        <input
          name="amount"
          inputMode="decimal"
          required
          placeholder="Como 12,40"
          pattern="\d+([.,]\d{1,2})?"
          title="En euros, como 12,40"
          value={fields.amount}
          onChange={(event) => set({ amount: event.currentTarget.value })}
        />
      </label>
      <label>
        Frecuencia
        <select
          name="frequency"
          value={fields.frequency}
          onChange={(event) =>
            set({ frequency: event.currentTarget.value as NewRecurring["frequency"] })
          }
        >
          <option value="monthly">Cada mes</option>
          <option value="yearly">Cada año</option>
        </select>
      </label>
      {fields.frequency === "yearly" && (
        <label>
          Mes
          <select
            name="month"
            value={fields.month}
            onChange={(event) => set({ month: event.currentTarget.value })}
          >
            {MONTHS.map((name, index) => (
              <option key={name} value={index + 1}>
                {name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        Día
        <input
          name="day"
          type="number"
          min={1}
          max={31}
          required
          value={fields.day}
          onChange={(event) => set({ day: event.currentTarget.value })}
        />
      </label>
      <label>
        Categoría
        <select
          name="category"
          value={fields.category}
          onChange={(event) => set({ category: event.currentTarget.value })}
        >
          {categories.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <label>
        Cuenta
        <select
          name="account"
          value={fields.account}
          onChange={(event) => set({ account: event.currentTarget.value })}
        >
          {accounts.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
      </label>
      <button type="submit" className="primary" disabled={busy}>
        Añadir pago
      </button>
    </form>
  );
}
