import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents } from "../../format/cents.ts";

type Movement = components["schemas"]["Movement"];
type Category = components["schemas"]["Category"];

export function MovementRow({
  movement,
  categories,
  busy,
  onConfirm,
  onChoose,
}: {
  movement: Movement;
  /** Every category: the row offers those of the movement's direction. */
  categories: Category[];
  busy: boolean;
  onConfirm: () => void;
  onChoose: (category: string, note: string) => void;
}) {
  const [choosing, setChoosing] = useState(false);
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
  return (
    <li>
      <span className="merchant">{who}</span>
      <span className="amount">{formatCents(movement.amount_cents)}</span>
      <span className="muted">{movement.date}</span>
      <span className="muted">{proposed}</span>
      {movement.proposal && <span className="muted wide">{movement.proposal.reason}</span>}
      {movement.memo && <span className="muted">{movement.memo}</span>}
      <div className="actions">
        <button type="button" disabled={busy} onClick={onConfirm}>
          Confirmar
        </button>
        {canChoose && (
          <button type="button" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}>
            {moneyIn ? "Es un ingreso" : "Cambiar categoría"}
          </button>
        )}
      </div>
      {choosing && (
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
