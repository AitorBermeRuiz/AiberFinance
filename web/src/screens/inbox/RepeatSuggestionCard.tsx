import type { components } from "../../api/schema.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";

type RepeatSuggestion = components["schemas"]["RepeatSuggestion"];

/** «¿Se repite cada mes?»: the same merchant and amount two months running. «Sí» adds the monthly
 * recurring payment as «Se repite» does on the expense; «No» is remembered and the card never returns. */
export function RepeatSuggestionCard({
  suggestion,
  onYes,
  onNo,
}: {
  suggestion: RepeatSuggestion;
  onYes: () => void;
  onNo: () => void;
}) {
  const asked = `¿Se repite cada mes? ${suggestion.merchant} · ${formatCents(suggestion.amount_cents)}`;
  return (
    <li aria-label={asked}>
      <h2 className="wide">{asked}</h2>
      <div className="actions">
        <WriteButton className="primary" onClick={onYes}>
          Sí
        </WriteButton>
        <WriteButton onClick={onNo}>No</WriteButton>
      </div>
    </li>
  );
}
