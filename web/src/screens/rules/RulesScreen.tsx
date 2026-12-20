import "./rules.css";
import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, useWriting, type Written, whileReadAgain, write } from "../../api/service.ts";
import { formatCents, parseCents } from "../../format/cents.ts";

type Rule = components["schemas"]["Rule"];
type Category = components["schemas"]["Category"];
type Asset = components["schemas"]["Asset"];
type Change = components["schemas"]["Change"];
type RuleChange = components["schemas"]["RuleChange"];
type NewRule = components["schemas"]["NewRule"];
type Kind = NewRule["kind"];

const KINDS: [Kind, string][] = [
  ["expense", "Gasto"],
  ["income", "Ingreso"],
  ["refund", "Reembolso"],
];

/** The owner's expense, income and refund rules, each read as its sentence, and the form that creates one or
 * edits the one chosen. */
export function RulesScreen() {
  const [rules, readRules] = useRead("/api/rules", "No se han podido leer las reglas.");
  const [categories] = useRead("/api/categories", "No se han podido leer las categorías.");
  const [assets] = useRead("/api/assets", "No se han podido leer los orígenes.");
  const [outcome, setOutcome] = useState("");
  // The rule the form edits; null while it creates one.
  const [editing, setEditing] = useState<Rule | null>(null);
  const busy = useWriting();
  const failed =
    rules.state === "failed"
      ? rules.why
      : categories.state === "failed"
        ? categories.why
        : assets.state === "failed"
          ? assets.why
          : null;

  // Whether the service made the change. A form that empties once its change is made does so with
  // the status, not after the read: what is typed while the list arrives is kept.
  async function change(sent: Promise<Written<Change | RuleChange> | null>, clear = () => {}) {
    const answer = await sent;
    if (answer === null) return false;
    setOutcome("made" in answer ? describe(answer.made) : answer.refused);
    if ("made" in answer) clear();
    // After every change, refused ones too: only the service knows which rules there are now.
    await whileReadAgain(readRules());
    return "made" in answer;
  }
  const save = async (rule: NewRule, clear?: () => void) => {
    // A change keeps the rule's kind: the service does not take it.
    const { kind, ...fields } = rule;
    const made = await change(
      editing === null
        ? write("POST", "/api/rules", "No se ha podido crear la regla.", rule)
        : write("PATCH", `/api/rules/${editing.id}`, "No se ha podido cambiar la regla.", fields),
      clear,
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
    <section aria-busy={rules.state === "reading"}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Clasificación</p>
          <h1>Reglas</h1>
          <p className="lede">Elige cómo clasificar los movimientos que se repiten.</p>
        </div>
      </div>
      <div className="splitview">
        <section className="card">
          <h2>Reglas guardadas</h2>
          <p role="status">{failed ?? outcome}</p>
          {rules.state === "read" && rules.data.rules.length > 0 && (
            <ul className="rows rules" aria-label="Reglas">
              {rules.data.rules.map((rule) => (
                <li key={rule.id}>
                  <span className="merchant wide">{rule.sentence}</span>
                  {/* A display name hides what the rule looks for in the merchant, or its contact. */}
                  {rule.display_name && (
                    <span className="muted wide">
                      {rule.kind === "expense"
                        ? `Busca «${rule.match_text}» en el comercio`
                        : `Pagos de «${rule.match_text}»`}
                    </span>
                  )}
                  {rule.frequency && (
                    <span className="muted wide">
                      También es un pago recurrente:{" "}
                      {rule.frequency === "monthly" ? "cada mes" : "cada año"}
                    </span>
                  )}
                  <div className="actions">
                    <button
                      type="button"
                      className="link"
                      disabled={busy}
                      onClick={() => setEditing(rule)}
                    >
                      Editar
                    </button>
                    <button
                      type="button"
                      className="link muted"
                      disabled={busy}
                      onClick={() => remove(rule)}
                    >
                      Borrar
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </section>
        {categories.state === "read" && (
          <RuleForm
            // A new form for each rule chosen, filled with it.
            key={editing?.id ?? "new"}
            rule={editing}
            categories={categories.data.categories}
            // Origen offers none until the assets arrive: every other rule needs none.
            assets={assets.state === "read" ? assets.data.assets : []}
            onSave={save}
            onCancel={() => setEditing(null)}
            onOutcome={setOutcome}
          />
        )}
      </div>
    </section>
  );
}

/** Creates a rule, or edits `rule` when there is one. Refused, it keeps what was typed. */
function RuleForm({
  rule,
  categories,
  assets,
  onSave,
  onCancel,
  onOutcome,
}: {
  rule: Rule | null;
  categories: Category[];
  assets: Asset[];
  /** `clear` empties a new rule's form as the status shows: an edited one is swapped. */
  onSave: (rule: NewRule, clear?: () => void) => Promise<boolean>;
  onCancel: () => void;
  onOutcome: (text: string) => void;
}) {
  const blank = {
    kind: "expense" as Kind,
    match_text: "",
    category: "",
    asset: "",
    amount: "",
    display_name: "",
    refund_merchant: "",
  };
  const [fields, setFields] = useState(
    rule === null
      ? blank
      : {
          kind: rule.kind,
          match_text: rule.match_text,
          category: rule.category ?? "",
          asset: rule.asset ?? "",
          // As typed: "12,40", without the sign or grouping formatCents shows.
          amount:
            rule.amount_cents === null ? "" : formatCents(rule.amount_cents).replace(/[^\d,]/g, ""),
          display_name: rule.display_name ?? "",
          refund_merchant: rule.refund_merchant ?? "",
        },
  );
  const set = (changed: Partial<typeof blank>) => setFields((now) => ({ ...now, ...changed }));
  const busy = useWriting();
  const { kind } = fields;

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cents = fields.amount.trim() === "" ? null : parseCents(fields.amount);
    if (cents === 0 || (cents === null && fields.amount.trim() !== "")) {
      onOutcome("Escribe el importe en euros, como 12,40, o déjalo vacío.");
      return;
    }
    // Every field of its kind, so an edit that empties one clears it.
    const common = {
      kind,
      match_text: fields.match_text,
      amount_cents: cents,
      display_name: fields.display_name || null,
    };
    await onSave(
      kind === "refund"
        ? { ...common, refund_merchant: fields.refund_merchant }
        : kind === "income"
          ? { ...common, category: fields.category, asset: fields.asset || null }
          : { ...common, category: fields.category },
      rule === null ? () => setFields(blank) : undefined,
    );
  }

  return (
    <form
      className="entry card"
      aria-label={rule === null ? "Nueva regla" : "Editar regla"}
      onSubmit={send}
    >
      <h2>{rule === null ? "Nueva regla" : "Editar regla"}</h2>
      {/* A rule keeps its kind: only a new one chooses it. */}
      {rule === null && (
        <label>
          Tipo de regla
          <select
            name="kind"
            value={kind}
            // Each kind has categories of its own.
            onChange={(event) => set({ kind: event.currentTarget.value as Kind, category: "" })}
          >
            {KINDS.map(([value, name]) => (
              <option key={value} value={value}>
                {name}
              </option>
            ))}
          </select>
        </label>
      )}
      <label>
        {kind === "expense" ? "Texto del comercio" : "Contacto"}
        <input
          name="match_text"
          required
          value={fields.match_text}
          onChange={(event) => set({ match_text: event.currentTarget.value })}
        />
      </label>
      {kind !== "refund" && (
        <label>
          Categoría
          <select
            name="category"
            required
            value={fields.category}
            onChange={(event) => set({ category: event.currentTarget.value })}
          >
            <option value="">Elige una categoría</option>
            {categories
              .filter((category) => category.kind === kind)
              .map((category) => (
                <option key={category.name} title={category.description}>
                  {category.name}
                </option>
              ))}
          </select>
        </label>
      )}
      {kind === "income" && (
        <label>
          Origen
          <select
            name="asset"
            value={fields.asset}
            onChange={(event) => set({ asset: event.currentTarget.value })}
          >
            <option value="">Sin origen</option>
            {assets.map((asset) => (
              <option key={asset.id}>{asset.name}</option>
            ))}
          </select>
        </label>
      )}
      <label>
        Importe exacto
        <input
          name="amount"
          inputMode="decimal"
          required={kind === "refund"}
          placeholder={kind === "refund" ? "Como 12,40" : "Opcional, como 12,40"}
          value={fields.amount}
          onChange={(event) => set({ amount: event.currentTarget.value })}
        />
      </label>
      {kind === "refund" && (
        <label>
          Comercio del gasto que devuelve
          <input
            name="refund_merchant"
            required
            value={fields.refund_merchant}
            onChange={(event) => set({ refund_merchant: event.currentTarget.value })}
          />
        </label>
      )}
      <label>
        Nombre a mostrar
        <input
          name="display_name"
          placeholder="Opcional"
          value={fields.display_name}
          onChange={(event) => set({ display_name: event.currentTarget.value })}
        />
      </label>
      <button type="submit" className="primary" disabled={busy}>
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
