import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents, parseCents } from "../../format/cents.ts";

type Movement = components["schemas"]["Movement"];
type Category = components["schemas"]["Category"];
type ExpectedRefund = components["schemas"]["ExpectedRefund"];

const FRACTIONS = ["1/2", "2/3", "3/4"] as const;

export function MovementRow({
  movement,
  categories,
  busy,
  onConfirm,
  onChoose,
  onExpect,
}: {
  movement: Movement;
  /** Every category: the row offers those of the movement's direction. */
  categories: Category[];
  busy: boolean;
  onConfirm: () => void;
  onChoose: (category: string, note: string) => void;
  /** Marks the expense expected refund, or clears the mark with neither field; whether it did. */
  onExpect: (expected: ExpectedRefund) => Promise<boolean>;
}) {
  // The form open under the row, if any.
  const [open, setOpen] = useState<"category" | "expected" | null>(null);
  const toggle = (form: "category" | "expected") => setOpen(open === form ? null : form);
  // Marking does not confirm, so the row stays: its form closes instead. Refused, it stays
  // open with what was typed, to correct it.
  const expect = async (expected: ExpectedRefund) => {
    if (await onExpect(expected)) setOpen(null);
  };
  const proposed = movement.splits.map((split) => split.category ?? "Reembolso").join(", ");
  // Money in names its contact. A transfer says neither who nor what.
  const who =
    movement.merchant ??
    movement.contact ??
    (movement.amount_cents < 0 ? "Sin comercio" : "Sin contacto");
  // Money out takes an expense category; money in, an income one: it is income, not a refund.
  // Not before the categories arrive: an empty picker would send no category.
  const moneyIn = movement.amount_cents > 0;
  const choices = categories.filter(
    (category) => category.kind === (moneyIn ? "income" : "expense"),
  );
  const canChoose = choices.length > 0 && movement.splits.length === 1;
  const isExpense = movement.splits.some((split) => split.kind === "expense");
  // Nothing once collected: the mark clears by itself.
  const owed = movement.owed_cents ?? 0;
  return (
    <li>
      <span className="merchant">{who}</span>
      <span className="amount">{formatCents(movement.amount_cents)}</span>
      <span className="muted">{movement.date}</span>
      <span className="muted">{proposed}</span>
      {movement.proposal && <span className="muted wide">{movement.proposal.reason}</span>}
      {movement.memo && <span className="muted">{movement.memo}</span>}
      {owed > 0 && <span className="wide">Por cobrar: {formatCents(owed)}</span>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={onConfirm}>
          Confirmar
        </button>
        {canChoose && (
          <button
            type="button"
            aria-expanded={open === "category"}
            onClick={() => toggle("category")}
          >
            {moneyIn ? "Es un ingreso" : "Cambiar categoría"}
          </button>
        )}
        {isExpense && (
          <button
            type="button"
            aria-expanded={open === "expected"}
            onClick={() => toggle("expected")}
          >
            Por cobrar
          </button>
        )}
      </div>
      {open === "expected" && (
        <form
          className="actions"
          aria-label="Por cobrar"
          onSubmit={(event) => {
            event.preventDefault();
            const cents = parseCents(String(new FormData(event.currentTarget).get("amount")));
            if (cents !== null) expect({ amount_cents: cents });
          }}
        >
          {/* The service works out the fraction of what the expense cost. */}
          {FRACTIONS.map((fraction) => (
            <button
              key={fraction}
              type="button"
              disabled={busy}
              onClick={() => expect({ fraction })}
            >
              {fraction}
            </button>
          ))}
          <label>
            Otro importe
            <input
              name="amount"
              inputMode="decimal"
              placeholder="12,40"
              pattern="\d+([.,]\d{1,2})?"
              title="En euros, como 12,40"
              required
              // Nothing expected back is no mark: the service would refuse it.
              onChange={(event) =>
                event.currentTarget.setCustomValidity(
                  parseCents(event.currentTarget.value) === 0
                    ? "Escribe un importe mayor que cero."
                    : "",
                )
              }
            />
          </label>
          <button type="submit" disabled={busy}>
            Guardar
          </button>
          {owed > 0 && (
            <button type="button" disabled={busy} onClick={() => expect({})}>
              Quitar la marca
            </button>
          )}
        </form>
      )}
      {open === "category" && (
        <form
          className="actions"
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            onChoose(String(data.get("category")), String(data.get("note")));
          }}
        >
          <label>
            Categoría
            {/* A refund has no category: the permanent one, listed last, is offered first. */}
            <select
              name="category"
              defaultValue={movement.splits[0]?.category ?? choices.at(-1)?.name}
            >
              {choices.map((category) => (
                <option key={category.name} title={category.description}>
                  {category.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Nota
            <input name="note" maxLength={500} placeholder="Opcional" />
          </label>
          <button type="submit" disabled={busy}>
            Guardar y confirmar
          </button>
        </form>
      )}
    </li>
  );
}
