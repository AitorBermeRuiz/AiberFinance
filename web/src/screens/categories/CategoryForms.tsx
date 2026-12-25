import { type FormEvent, type ReactNode, useState } from "react";
import type { components } from "../../api/schema.ts";
import { changedFrom } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { parseCents, typedCents } from "../../format/cents.ts";
import { RENTAS } from "../assets/AssetField.tsx";

export type Category = components["schemas"]["Category"];
type NewCategory = components["schemas"]["NewCategory"];
type CategoryPatch = components["schemas"]["CategoryPatch"];
type NewCap = components["schemas"]["NewCap"];

const DESCRIPTION_NOTE =
  "La IA recibe esta descripción para clasificar: si la cambias, cambian sus próximas propuestas.";

/** What the owner is doing with the form: adding a category, or one thing to a category. */
export type Mode = { form: "new" } | { form: "edit" | "cap" | "retire"; category: Category };

/** The form of the mode: it reports whether the service made the change, and keeps what was typed
 * when it did not. */
export function CategoryForm({
  mode,
  categories,
  month,
  onAdd,
  onEdit,
  onCap,
  onRetire,
  onCancel,
  onOutcome,
}: {
  mode: Mode;
  categories: Category[];
  /** This month, 'YYYY-MM': the cap's default start. */
  month: string;
  onAdd: (category: NewCategory, clear: () => void) => Promise<boolean>;
  onEdit: (id: number, patch: CategoryPatch) => Promise<boolean>;
  onCap: (id: number, cap: NewCap) => Promise<boolean>;
  onRetire: (id: number, mergeInto: number) => Promise<boolean>;
  onCancel: () => void;
  onOutcome: (text: string) => void;
}) {
  switch (mode.form) {
    case "new":
      return <AddForm month={month} onAdd={onAdd} onOutcome={onOutcome} />;
    case "edit":
      return <EditForm category={mode.category} onEdit={onEdit} onCancel={onCancel} />;
    case "cap":
      return (
        <CapForm
          category={mode.category}
          month={month}
          onCap={onCap}
          onCancel={onCancel}
          onOutcome={onOutcome}
        />
      );
    case "retire":
      return (
        <RetireForm
          category={mode.category}
          categories={categories}
          onRetire={onRetire}
          onCancel={onCancel}
        />
      );
  }
}

function Form({
  title,
  onSubmit,
  submit,
  onCancel,
  children,
}: {
  title: string;
  onSubmit: () => void;
  submit: string;
  onCancel?: () => void;
  children: ReactNode;
}) {
  return (
    <form
      className="entry card"
      aria-label={title}
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <h2>{title}</h2>
      {children}
      <WriteButton type="submit" className="primary">
        {submit}
      </WriteButton>
      {onCancel && (
        <button type="button" onClick={onCancel}>
          Cancelar
        </button>
      )}
    </form>
  );
}

const asCap = (typed: string, onOutcome: (text: string) => void) => {
  const cents = parseCents(typed);
  if (cents === null || cents === 0) {
    onOutcome("Escribe el tope en euros, como 38,60.");
    return null;
  }
  return cents;
};

function AddForm({
  month,
  onAdd,
  onOutcome,
}: {
  month: string;
  onAdd: (category: NewCategory, clear: () => void) => Promise<boolean>;
  onOutcome: (text: string) => void;
}) {
  const blank = {
    name: "",
    kind: "expense" as NewCategory["kind"],
    description: "",
    cap: "",
    outsideTotals: false,
  };
  const [fields, setFields] = useState(blank);
  const set = (changed: Partial<typeof blank>) => setFields((now) => ({ ...now, ...changed }));
  const expense = fields.kind === "expense";
  // A category that counts in nothing has no cap: nothing in it is budgeted.
  const capped = expense && !fields.outsideTotals;
  // A deposit received through the bank is income that counts in nothing, as one paid back is.
  async function send() {
    const cents = capped ? asCap(fields.cap, onOutcome) : null;
    if (capped && cents === null) return;
    // Emptied as the status shows, so what is typed while the list is read again is kept.
    await onAdd(
      {
        name: fields.name,
        kind: fields.kind,
        description: fields.description,
        cap_cents: cents,
        counts_in_totals: !fields.outsideTotals,
      },
      () => setFields(blank),
    );
  }
  return (
    <Form title="Nueva categoría" onSubmit={send} submit="Añadir categoría">
      <label>
        Nombre
        <input
          name="name"
          required
          value={fields.name}
          onChange={(event) => set({ name: event.currentTarget.value })}
        />
      </label>
      <label>
        Tipo
        <select
          name="kind"
          value={fields.kind}
          onChange={(event) => set({ kind: event.currentTarget.value as NewCategory["kind"] })}
        >
          <option value="expense">Gasto</option>
          <option value="income">Ingreso</option>
        </select>
      </label>
      <label>
        Descripción
        <textarea
          name="description"
          required
          value={fields.description}
          onChange={(event) => set({ description: event.currentTarget.value })}
        />
        <small className="muted">{DESCRIPTION_NOTE}</small>
      </label>
      <label>
        {/* One line: a label stacks its children. */}
        <span>
          <input
            name="outsideTotals"
            type="checkbox"
            checked={fields.outsideTotals}
            onChange={(event) => set({ outsideTotals: event.currentTarget.checked })}
          />
          No cuenta en ningún total
        </span>
        <small className="muted">
          Para dinero que se guarda y se devuelve, como una fianza que pasa por el banco: solo mueve
          el saldo de la cuenta.
        </small>
      </label>
      {capped && (
        <label>
          Tope mensual
          <input
            name="cap"
            inputMode="decimal"
            required
            placeholder="Como 38,60"
            value={fields.cap}
            onChange={(event) => set({ cap: event.currentTarget.value })}
          />
          <small className="muted">Vale desde este mes ({month}).</small>
        </label>
      )}
    </Form>
  );
}

function EditForm({
  category,
  onEdit,
  onCancel,
}: {
  category: Category;
  onEdit: (id: number, patch: CategoryPatch) => Promise<boolean>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(category.name);
  const [description, setDescription] = useState(category.description);
  return (
    <Form
      title={`Editar ${category.name}`}
      submit="Guardar cambios"
      onCancel={onCancel}
      onSubmit={() => onEdit(category.id, changedFrom(category, { name, description }))}
    >
      <label>
        Nombre
        <input
          name="name"
          required
          disabled={category.fixed}
          value={name}
          onChange={(event) => setName(event.currentTarget.value)}
        />
        {category.fixed && <small className="muted">Una categoría fija no cambia de nombre.</small>}
      </label>
      <label>
        Descripción
        <textarea
          name="description"
          required
          value={description}
          onChange={(event) => setDescription(event.currentTarget.value)}
        />
        <small className="muted">{DESCRIPTION_NOTE}</small>
      </label>
    </Form>
  );
}

function CapForm({
  category,
  month,
  onCap,
  onCancel,
  onOutcome,
}: {
  category: Category;
  month: string;
  onCap: (id: number, cap: NewCap) => Promise<boolean>;
  onCancel: () => void;
  onOutcome: (text: string) => void;
}) {
  const [amount, setAmount] = useState(
    category.cap_cents === null ? "" : typedCents(category.cap_cents),
  );
  const [from, setFrom] = useState(month);
  return (
    <Form
      title={`Tope de ${category.name}`}
      submit="Guardar tope"
      onCancel={onCancel}
      onSubmit={() => {
        const cents = asCap(amount, onOutcome);
        if (cents !== null) void onCap(category.id, { amount_cents: cents, from_month: from });
      }}
    >
      <label>
        Tope mensual
        <input
          name="cap"
          inputMode="decimal"
          required
          value={amount}
          onChange={(event) => setAmount(event.currentTarget.value)}
        />
      </label>
      <label>
        Desde el mes
        <input
          name="from"
          type="month"
          required
          value={from}
          onChange={(event) => setFrom(event.currentTarget.value)}
        />
        <small className="muted">
          Vale desde ese mes hasta que lo cambies; los meses anteriores conservan el suyo.
        </small>
      </label>
    </Form>
  );
}

function RetireForm({
  category,
  categories,
  onRetire,
  onCancel,
}: {
  category: Category;
  categories: Category[];
  onRetire: (id: number, mergeInto: number) => Promise<boolean>;
  onCancel: () => void;
}) {
  // Only a category that counts the same way: one of the flat, or one outside the totals, would
  // change the budget's figures. Otros starts chosen, so a tap that picks nothing keeps the budget.
  const targets = categories.filter(
    (c) =>
      c.kind === category.kind &&
      c.id !== category.id &&
      c.name !== RENTAS &&
      c.has_asset === category.has_asset &&
      c.counts_in_totals === category.counts_in_totals,
  );
  const [target, setTarget] = useState(String(targets.find((c) => c.fixed)?.id ?? ""));
  return (
    <Form
      title={`Retirar ${category.name}`}
      submit="Fusionar y retirar"
      onCancel={onCancel}
      onSubmit={() => onRetire(category.id, Number(target))}
    >
      <label>
        Fusionar con
        <select
          name="target"
          required
          value={target}
          onChange={(event) => setTarget(event.currentTarget.value)}
        >
          <option value="">Elige una categoría</option>
          {targets.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <small className="muted">
          Todos sus movimientos y reglas, de cualquier fecha, pasan a esa categoría, y deja de
          ofrecerse desde este mes. Los meses anteriores conservan su tope en el presupuesto, pero
          lo gastado en esta categoría aparece ya en la otra.
        </small>
      </label>
    </Form>
  );
}
