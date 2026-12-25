import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useWriting } from "../../api/service.ts";
import { typedCents } from "../../format/cents.ts";
import { signedCents } from "./euros.ts";

type Account = components["schemas"]["Account"];
type AccountToAdd = components["schemas"]["AccountToAdd"];

const KINDS: [AccountToAdd["kind"], string][] = [
  ["bank", "Cuenta de banco"],
  ["cash", "Efectivo"],
  ["investments", "Inversiones"],
];

/** Adds an account, or edits `account` when there is one. Refused, it keeps what was typed. */
export function AccountForm({
  account,
  onSave,
  onCancel,
  onProblem,
}: {
  account: Account | null;
  /** `clear` empties a new account's form as the status shows: an edited one is swapped. */
  onSave: (fields: AccountToAdd, clear?: () => void) => Promise<boolean>;
  onCancel: () => void;
  onProblem: (text: string) => void;
}) {
  const blank = {
    name: "",
    kind: "bank" as AccountToAdd["kind"],
    bank: "",
    start: "",
    opening: "",
  };
  const [fields, setFields] = useState(
    account === null
      ? blank
      : {
          name: account.name,
          kind: account.kind,
          bank: account.bank ?? "",
          start: account.start_date,
          opening: typedCents(account.opening_balance_cents),
        },
  );
  const set = (changed: Partial<typeof blank>) => setFields((now) => ({ ...now, ...changed }));
  const busy = useWriting();

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cents = fields.opening.trim() === "" ? 0 : signedCents(fields.opening);
    if (cents === null) {
      onProblem("Escribe el saldo inicial en euros, como 1.234,56.");
      return;
    }
    await onSave(
      {
        name: fields.name,
        kind: fields.kind,
        bank: fields.kind === "bank" && fields.bank.trim() !== "" ? fields.bank.trim() : null,
        start_date: fields.start,
        opening_balance_cents: cents,
      },
      account === null ? () => setFields(blank) : undefined,
    );
  }

  const title = account === null ? "Nueva cuenta" : "Editar cuenta";
  return (
    <form className="entry card" aria-label={title} onSubmit={send}>
      <h2>{title}</h2>
      <label>
        Nombre de la cuenta
        <input
          name="name"
          required
          value={fields.name}
          onChange={(event) => set({ name: event.currentTarget.value })}
        />
      </label>
      <label>
        Tipo de cuenta
        <select
          name="kind"
          value={fields.kind}
          onChange={(event) => set({ kind: event.currentTarget.value as AccountToAdd["kind"] })}
        >
          {KINDS.map(([value, name]) => (
            <option key={value} value={value}>
              {name}
            </option>
          ))}
        </select>
      </label>
      {fields.kind === "bank" && (
        <label>
          Banco de sus avisos
          <input
            name="bank"
            placeholder="Como openbank"
            value={fields.bank}
            onChange={(event) => set({ bank: event.currentTarget.value })}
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
      <label>
        Saldo inicial
        <input
          name="opening_balance"
          inputMode="decimal"
          placeholder="Como 1.234,56"
          value={fields.opening}
          onChange={(event) => set({ opening: event.currentTarget.value })}
        />
      </label>
      <button type="submit" className="primary" disabled={busy}>
        {account === null ? "Añadir cuenta" : "Guardar cuenta"}
      </button>
      {account !== null && (
        <button type="button" onClick={onCancel}>
          Cancelar
        </button>
      )}
    </form>
  );
}
