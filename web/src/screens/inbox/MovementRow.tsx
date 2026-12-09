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
  /** The expense categories to choose from. */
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
  // Only an expense's category is chosen here; incoming money is split in a later ticket.
  // Not before the categories arrive: an empty picker would send no category.
  const canChoose =
    categories.length > 0 && movement.splits.length === 1 && movement.splits[0]?.kind === "expense";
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
            Cambiar categoría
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
            <select name="category" defaultValue={movement.splits[0]?.category ?? undefined}>
              {categories.map((category) => (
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
