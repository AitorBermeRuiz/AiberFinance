import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents } from "../../format/cents.ts";

type AdvanceNoticeQuestion = components["schemas"]["AdvanceNoticeQuestion"];
type Category = components["schemas"]["Category"];
type Frequency = components["schemas"]["AdvanceNoticeAnswer"]["frequency"];

/** «<Banco> anuncia un cargo…, ¿se repite?»: the bank's advance notice of a charge that no
 * recurring payment expects. «Sí» adds the payment; it is no movement, so there is nothing to confirm. */
export function AdvanceNoticeCard({
  question,
  categories,
  onAccept,
  onIgnore,
}: {
  question: AdvanceNoticeQuestion;
  /** The expense categories to choose from; none until they arrive, and «Sí» is then not offered. */
  categories: Category[];
  /** Adds the payment; whether it did. */
  onAccept: (category: string, frequency: Frequency) => Promise<boolean>;
  onIgnore: () => void;
}) {
  const [adding, setAdding] = useState(false);
  const [category, setCategory] = useState(categories[0]?.name ?? "");
  const [frequency, setFrequency] = useState<Frequency>("monthly");
  const day = Number(question.due_date.slice(8));
  const asked = `${question.bank} anuncia un cargo de ${formatCents(question.amount_cents)} de ${question.issuer} el día ${day}. ¿Se repite?`;
  return (
    <li aria-label={asked}>
      <h2 className="wide">{asked}</h2>
      <div className="actions">
        <WriteButton
          className="primary"
          aria-expanded={adding}
          disabled={categories.length === 0}
          onClick={() => setAdding(!adding)}
        >
          Sí
        </WriteButton>
        <WriteButton onClick={onIgnore}>Ignorar</WriteButton>
      </div>
      {adding && (
        <form
          className="actions"
          aria-label="Se repite"
          onSubmit={async (event) => {
            event.preventDefault();
            await onAccept(category || (categories[0]?.name ?? ""), frequency);
          }}
        >
          <label>
            Categoría
            <select
              name="category"
              value={category}
              onChange={(event) => setCategory(event.currentTarget.value)}
            >
              {categories.map((choice) => (
                <option key={choice.name}>{choice.name}</option>
              ))}
            </select>
          </label>
          <label>
            Frecuencia
            <select
              name="frequency"
              value={frequency}
              onChange={(event) => setFrequency(event.currentTarget.value as Frequency)}
            >
              <option value="monthly">Cada mes</option>
              <option value="yearly">Cada año</option>
            </select>
          </label>
          <WriteButton type="submit" className="primary">
            Guardar
          </WriteButton>
        </form>
      )}
    </li>
  );
}
