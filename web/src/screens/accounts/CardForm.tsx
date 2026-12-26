import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { changedFrom } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { typedCents } from "../../format/cents.ts";
import { signedCents } from "./euros.ts";

type Account = components["schemas"]["Account"];
type Card = components["schemas"]["Card"];
type NewCard = components["schemas"]["NewCard"];
type CardPatch = components["schemas"]["CardPatch"];

const KINDS: [NewCard["kind"], string][] = [
  ["debit", "Débito"],
  ["credit", "Crédito"],
  ["virtual", "Virtual"],
];
const OPENING: Record<NewCard["kind"], string> = {
  debit: "",
  credit: "Importe sin liquidar al empezar",
  virtual: "Lo que quedaba al empezar",
};

/** Adds a card to one of `accounts`, or edits `card` when there is one. Its last four digits are
 * written once, here, and never shown again. */
export function CardForm({
  card,
  accounts,
  onAdd,
  onChange,
  onCancel,
  onProblem,
}: {
  card: Card | null;
  accounts: Account[];
  /** `clear` empties the form as the status shows, so what is typed while the list arrives is kept. */
  onAdd: (card: NewCard, clear: () => void) => Promise<boolean>;
  onChange: (id: number, patch: CardPatch) => Promise<boolean>;
  onCancel: () => void;
  onProblem: (text: string) => void;
}) {
  const blank = {
    account: String(accounts[0]?.id ?? ""),
    kind: "credit" as NewCard["kind"],
    name: "",
    last4: "",
    start: "",
    opening: "",
  };
  const [fields, setFields] = useState(
    card === null
      ? blank
      : {
          ...blank,
          kind: card.kind,
          name: card.name,
          start: card.start_date,
          opening: typedCents(card.opening_cents),
        },
  );
  const set = (changed: Partial<typeof blank>) => setFields((now) => ({ ...now, ...changed }));
  const noOpening = fields.kind === "debit";

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cents = noOpening || fields.opening.trim() === "" ? 0 : signedCents(fields.opening);
    if (cents === null) {
      onProblem("Escribe el importe en euros, como 86,47.");
      return;
    }
    // An edited card's form is swapped for a new one once its change is made.
    if (card === null)
      await onAdd(
        {
          account_id: Number(fields.account),
          kind: fields.kind,
          name: fields.name,
          last4: fields.last4 === "" ? null : fields.last4,
          start_date: fields.start,
          opening_cents: cents,
        },
        () => setFields(blank),
      );
    else
      await onChange(
        card.id,
        changedFrom(card, { name: fields.name, start_date: fields.start, opening_cents: cents }),
      );
  }

  const title = card === null ? "Nueva tarjeta" : "Editar tarjeta";
  return (
    <form className="entry card" aria-label={title} onSubmit={send}>
      <h2>{title}</h2>
      {card === null && (
        <>
          <label>
            Cuenta de la tarjeta
            <select
              name="account"
              value={fields.account}
              onChange={(event) => set({ account: event.currentTarget.value })}
            >
              {accounts.map((account) => (
                <option key={account.id} value={account.id}>
                  {account.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Tipo de tarjeta
            <select
              name="kind"
              value={fields.kind}
              onChange={(event) => set({ kind: event.currentTarget.value as NewCard["kind"] })}
            >
              {KINDS.map(([value, name]) => (
                <option key={value} value={value}>
                  {name}
                </option>
              ))}
            </select>
          </label>
        </>
      )}
      <label>
        Nombre de la tarjeta
        <input
          name="name"
          required
          value={fields.name}
          onChange={(event) => set({ name: event.currentTarget.value })}
        />
      </label>
      {card === null && (
        <label>
          Últimas cuatro cifras
          <input
            name="last4"
            inputMode="numeric"
            autoComplete="off"
            placeholder="Cuatro cifras, solo para reconocerla"
            value={fields.last4}
            onChange={(event) => set({ last4: event.currentTarget.value })}
          />
        </label>
      )}
      <label>
        Empieza el
        <input
          type="date"
          name="start_date"
          required
          value={fields.start}
          onChange={(event) => set({ start: event.currentTarget.value })}
        />
      </label>
      {!noOpening && (
        <label>
          {OPENING[fields.kind]}
          <input
            name="opening"
            inputMode="decimal"
            placeholder="Como 86,47"
            value={fields.opening}
            onChange={(event) => set({ opening: event.currentTarget.value })}
          />
        </label>
      )}
      <WriteButton type="submit" className="primary">
        {card === null ? "Añadir tarjeta" : "Guardar tarjeta"}
      </WriteButton>
      {card !== null && (
        <button type="button" onClick={onCancel}>
          Cancelar
        </button>
      )}
    </form>
  );
}
