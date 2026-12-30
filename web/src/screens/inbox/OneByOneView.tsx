import { Fragment, type PointerEvent, type ReactNode, useState } from "react";
import type { components } from "../../api/schema.ts";
import { lacksExpense } from "./lacksExpense.ts";
import type { Form } from "./MovementRow.tsx";
import { isRefund, paysBackCategory } from "./refunds.ts";

type Movement = components["schemas"]["Movement"];

/** How far a finger or the mouse must travel across the card, and mostly sideways, to count. */
const SWIPE_PIXELS = 80;

/** The Inbox one by one, oldest first: a card to swipe. Right confirms; left opens the change
 * of category, or on a refund, or a payment without its expense, the list of expenses. Saltar
 * moves on and brings the card back when the others are done. Each gesture is also a button of the
 * row, so a mouse and a screen reader do the same. renderRow draws the row, open on a form when asked. */
export function OneByOneView({
  movements,
  onConfirm,
  renderRow,
}: {
  movements: Movement[];
  onConfirm: (movement: Movement) => void;
  renderRow: (movement: Movement, startOpen: Form | null) => ReactNode;
}) {
  const [skipped, setSkipped] = useState<number[]>([]);
  // The card the owner swiped left: its row opens on a form.
  const [changing, setChanging] = useState<number | null>(null);
  const [from, setFrom] = useState<{ x: number; y: number; card: Movement } | null>(null);
  const waiting = movements.filter((movement) => !skipped.includes(movement.id));
  // The cards that have been on screen go first. So an older movement that arrives meanwhile, from
  // a statement or a notice, does not take the place of the card on screen, with what is typed in
  // it; and one that an undo brings back does.
  const [seen, setSeen] = useState<number[]>([]);
  const card = waiting.find((movement) => seen.includes(movement.id)) ?? waiting[0];
  if (card && !seen.includes(card.id)) setSeen([...seen, card.id]);

  function release(event: PointerEvent) {
    const start = from;
    setFrom(null);
    if (!start || !card) return;
    // Read again under the finger, it may be another card, or say another thing.
    if (JSON.stringify(start.card) !== JSON.stringify(card)) return;
    const across = event.clientX - start.x;
    const down = event.clientY - start.y;
    if (Math.abs(across) < SWIPE_PIXELS || Math.abs(across) < 2 * Math.abs(down)) return;
    if (across > 0) onConfirm(card);
    else setChanging(card.id);
  }

  if (!card) {
    return (
      <section aria-label="Una a una">
        <p className="muted">
          {skipped.length > 0 ? "Has saltado todo lo que queda." : "Nada que revisar."}
        </p>
        {skipped.length > 0 && (
          <button type="button" onClick={() => setSkipped([])}>
            Volver a empezar
          </button>
        )}
      </section>
    );
  }
  const paysBack = lacksExpense(card) || isRefund(card) || card.splits.some(paysBackCategory);
  return (
    <section
      aria-label="Una a una"
      className="swipe"
      onPointerDown={(event) => {
        // A button or a field is for tapping and typing, not for swiping.
        if ((event.target as Element).closest("button, input, select, textarea")) return;
        // Captured, so the release reaches the card even beyond its edge.
        event.currentTarget.setPointerCapture(event.pointerId);
        setFrom({ x: event.clientX, y: event.clientY, card });
      }}
      onPointerUp={release}
      onPointerCancel={() => setFrom(null)}
    >
      <p className="muted">
        Quedan {waiting.length}. Desliza a la derecha para confirmar y a la izquierda para cambiar.
      </p>
      <ul className="rows">
        <Fragment key={`${card.id}-${changing === card.id}`}>
          {renderRow(card, changing === card.id ? (paysBack ? "other" : "category") : null)}
        </Fragment>
      </ul>
      <button type="button" className="link" onClick={() => setSkipped([...skipped, card.id])}>
        Saltar
      </button>
    </section>
  );
}
