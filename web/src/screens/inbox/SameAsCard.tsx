import type { components } from "../../api/schema.ts";
import { useWriting } from "../../api/service.ts";
import { formatCents } from "../../format/cents.ts";

type SameAsQuestion = components["schemas"]["SameAsQuestion"];

/** «¿Es el que apuntaste?»: a notice and a movement entered by hand that could be the same. */
export function SameAsCard({
  question: { notice, entered },
  onSame,
  onTwo,
}: {
  question: SameAsQuestion;
  onSame: () => void;
  onTwo: () => void;
}) {
  const busy = useWriting();
  const who =
    notice.display_name ?? notice.merchant ?? notice.contact ?? notice.memo ?? "Sin comercio";
  return (
    <li aria-label={`¿Es el que apuntaste? ${who}`}>
      <h2 className="wide">¿Es el que apuntaste?</h2>
      <span className="merchant">{who}</span>
      <span className="amount">{formatCents(notice.amount_cents)}</span>
      <span className="muted">Aviso del {notice.date}</span>
      <span className="muted">{notice.card ?? notice.account}</span>
      <span className="merchant">{entered.memo ?? "Sin concepto"}</span>
      <span className="amount">{formatCents(entered.amount_cents)}</span>
      <span className="muted">Apuntado a mano del {entered.date}</span>
      <span className="muted">
        {entered.splits.map((split) => split.category ?? "Reembolso").join(", ")}
      </span>
      <div className="actions">
        <button type="button" className="primary" disabled={busy} onClick={onSame}>
          Es el mismo
        </button>
        <button type="button" disabled={busy} onClick={onTwo}>
          Son dos
        </button>
      </div>
    </li>
  );
}
