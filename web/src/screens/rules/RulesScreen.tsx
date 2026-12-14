import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useWriting, type Written, whileReadAgain, write } from "../../api/service.ts";
import { formatCents, parseCents } from "../../format/cents.ts";

type Rule = components["schemas"]["Rule"];
type Category = components["schemas"]["Category"];
type Change = components["schemas"]["Change"];
type RuleChange = components["schemas"]["RuleChange"];
// What the form writes; a new rule also says its kind, which a change keeps.
type NewRule = Omit<components["schemas"]["NewRule"], "kind">;

/** The owner's expense rules, each read as its sentence, and the form that creates one or
 * edits the one chosen. */
export function RulesScreen() {
  const [rules, readRules] = useRead("/api/rules", "No se han podido leer las reglas.");
  const [categories] = useRead("/api/categories", "No se han podido leer las categorías.");
  const [outcome, setOutcome] = useState("");
  // The rule the form edits; null while it creates one.
  const [editing, setEditing] = useState<Rule | null>(null);
  const busy = useWriting();
  const failed =
    rules.state === "failed" ? rules.why : categories.state === "failed" ? categories.why : null;

  // Whether the service made the change.
  async function change(sent: Promise<Written<Change | RuleChange> | null>) {
    const answer = await sent;
    if (answer === null) return false;
    setOutcome("made" in answer ? describe(answer.made) : answer.refused);
    // After every change, refused ones too: only the service knows which rules there are now.
    await whileReadAgain(readRules());
    return "made" in answer;
  }
  const save = async (rule: NewRule) => {
    const made = await change(
      editing === null
        ? write("POST", "/api/rules", "No se ha podido crear la regla.", {
            kind: "expense",
            ...rule,
          })
        : write("PATCH", `/api/rules/${editing.id}`, "No se ha podido cambiar la regla.", rule),
    );
    if (made) setEditing(null);
    return made;
  };
  const remove = async (rule: Rule) => {
    const made = await change(
      write("DELETE", `/api/rules/${rule.id}`, "No se ha podido borrar la regla."),
    );
    if (made && editing?.id === rule.id) setEditing(null);
  };

  return (
    <section className="card" aria-busy={rules.state === "reading"}>
      <h1>Reglas</h1>
      <p role="status">{failed ?? outcome}</p>
      {rules.state === "read" && rules.data.rules.length > 0 && (
        <ul className="rows" aria-label="Reglas">
          {rules.data.rules.map((rule) => (
            <li key={rule.id}>
              <span className="merchant wide">{rule.sentence}</span>
              {/* A display name hides what the rule looks for in the merchant. */}
              {rule.display_name && (
                <span className="muted wide">Busca «{rule.match_text}» en el comercio</span>
              )}
              <div className="actions">
                <button type="button" disabled={busy} onClick={() => setEditing(rule)}>
                  Editar
                </button>
                <button type="button" disabled={busy} onClick={() => remove(rule)}>
                  Borrar
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {categories.state === "read" && (
        <RuleForm
          // A new form for each rule chosen, filled with it.
          key={editing?.id ?? "new"}
          rule={editing}
          categories={categories.data.categories.filter((category) => category.kind === "expense")}
          onSave={save}
          onCancel={() => setEditing(null)}
          onOutcome={setOutcome}
        />
      )}
    </section>
  );
}

/** Creates a rule, or edits `rule` when there is one. Refused, it keeps what was typed. */
function RuleForm({
  rule,
  categories,
  onSave,
  onCancel,
  onOutcome,
}: {
  rule: Rule | null;
  categories: Category[];
  onSave: (rule: NewRule) => Promise<boolean>;
  onCancel: () => void;
  onOutcome: (text: string) => void;
}) {
  const blank = { match_text: "", category: "", amount: "", display_name: "" };
  const [fields, setFields] = useState(
    rule === null
      ? blank
      : {
          match_text: rule.match_text,
          category: rule.category ?? "",
          // As typed: "12,40", without the sign or grouping formatCents shows.
          amount:
            rule.amount_cents === null ? "" : formatCents(rule.amount_cents).replace(/[^\d,]/g, ""),
          display_name: rule.display_name ?? "",
        },
  );
  const set = (changed: Partial<typeof blank>) => setFields((now) => ({ ...now, ...changed }));
  const busy = useWriting();

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cents = fields.amount.trim() === "" ? null : parseCents(fields.amount);
    if (cents === 0 || (cents === null && fields.amount.trim() !== "")) {
      onOutcome("Escribe el importe en euros, como 12,40, o déjalo vacío.");
      return;
    }
    // Every field, so an edit that empties the amount or the name clears it.
    const made = await onSave({
      match_text: fields.match_text,
      category: fields.category,
      amount_cents: cents,
      display_name: fields.display_name || null,
    });
    if (made) setFields(blank);
  }

  return (
    <form
      className="entry"
      aria-label={rule === null ? "Nueva regla" : "Editar regla"}
      onSubmit={send}
    >
      <h2>{rule === null ? "Nueva regla" : "Editar regla"}</h2>
      <label>
        Texto del comercio
        <input
          name="match_text"
          required
          value={fields.match_text}
          onChange={(event) => set({ match_text: event.currentTarget.value })}
        />
      </label>
      <label>
        Categoría
        <select
          name="category"
          required
          value={fields.category}
          onChange={(event) => set({ category: event.currentTarget.value })}
        >
          <option value="">Elige una categoría</option>
          {categories.map((category) => (
            <option key={category.name} title={category.description}>
              {category.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Importe exacto
        <input
          name="amount"
          inputMode="decimal"
          placeholder="Opcional, como 12,40"
          value={fields.amount}
          onChange={(event) => set({ amount: event.currentTarget.value })}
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
      <button type="submit" disabled={busy}>
        {rule === null ? "Crear regla" : "Guardar cambios"}
      </button>
      {rule !== null && (
        <button type="button" onClick={onCancel}>
          Cancelar
        </button>
      )}
    </form>
  );
}

/** The service's summary and, when the rule confirmed pending movements, how many. */
function describe(made: Change | RuleChange): string {
  const confirmed = "confirmed" in made ? made.confirmed.length : 0;
  if (confirmed === 0) return made.summary;
  return `${made.summary} Confirma ${confirmed} ${confirmed === 1 ? "pendiente" : "pendientes"}.`;
}
