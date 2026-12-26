import { type FormEvent, useState } from "react";
import type { components } from "../../api/schema.ts";
import { useRead, write } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents, parseCents } from "../../format/cents.ts";
import { type Asset, AssetField, RENTAS } from "../assets/AssetField.tsx";

type Account = components["schemas"]["Account"];
type Category = components["schemas"]["Category"];
type Movement = components["schemas"]["Movement"];

/** The "+" screen: the owner enters a movement by hand. With a category it is confirmed;
 * without one it waits in the inbox with what the service proposes. */
export function NewMovementScreen() {
  const [accounts] = useRead("/api/accounts", "No se han podido leer las cuentas.");
  const [categories] = useRead("/api/categories", "No se han podido leer las categorías.");
  const [assets] = useRead("/api/assets", "No se han podido leer los orígenes.");
  const [outcome, setOutcome] = useState("");
  const failed =
    accounts.state === "failed"
      ? accounts.why
      : categories.state === "failed"
        ? categories.why
        : assets.state === "failed"
          ? assets.why
          : null;
  const reading =
    accounts.state === "reading" || categories.state === "reading" || assets.state === "reading";

  return (
    <section aria-busy={failed === null && reading}>
      <div className="page-heading">
        <div>
          <p className="eyebrow">Entrada manual</p>
          <h1>Apuntar un movimiento</h1>
          <p className="lede">
            Anota una salida o una entrada. La categoría decide si queda pendiente.
          </p>
        </div>
      </div>
      <p role="status">{failed ?? outcome}</p>
      {/* The form alone, as wide as the board's left column. */}
      <div className="splitview">
        {accounts.state === "read" && categories.state === "read" && assets.state === "read" && (
          <EntryForm
            // Inversiones only moves by transfers: nothing is typed into it.
            accounts={accounts.data.accounts.filter((account) => account.kind !== "investments")}
            categories={categories.data.categories}
            assets={assets.data.assets}
            onOutcome={setOutcome}
          />
        )}
      </div>
    </section>
  );
}

/** The form itself, which exists only once its choices have arrived. onOutcome: what to tell
 * the owner about what was entered, or why it was not. */
function EntryForm({
  accounts,
  categories,
  assets,
  onOutcome,
}: {
  accounts: Account[];
  categories: Category[];
  assets: Asset[];
  onOutcome: (text: string) => void;
}) {
  const blank = {
    account: (accounts.find((account) => account.kind === "cash") ?? accounts[0])?.name ?? "",
    moneyOut: true,
    amount: "",
    date: today(),
    memo: "",
    category: "",
    asset: "",
  };
  const [fields, setFields] = useState(blank);
  const set = (changed: Partial<typeof blank>) => setFields((now) => ({ ...now, ...changed }));

  async function enter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const cents = parseCents(fields.amount);
    if (cents === null || cents === 0) {
      onOutcome("Escribe el importe en euros, como 12,40.");
      return;
    }
    const answer = await write("POST", "/api/movements", "No se ha podido apuntar.", {
      account: fields.account,
      amount_cents: fields.moneyOut ? -cents : cents,
      date: fields.date,
      memo: fields.memo || null,
      category: fields.category || null,
      asset: fields.category === RENTAS ? fields.asset || null : null,
    });
    if (answer === null) return;
    if ("made" in answer) {
      // As a form's own reset: the direction is not a field of this entry but of the next too,
      // so it is the one chosen now, which may not be the one this entry was sent with.
      setFields((now) => ({ ...blank, moneyOut: now.moneyOut }));
      onOutcome(describe(answer.made));
    } else {
      // Refused, the form keeps what was typed, to correct it.
      onOutcome(answer.refused);
    }
  }

  const kind = fields.moneyOut ? "expense" : "income";
  return (
    <form className="entry card fields" onSubmit={enter}>
      <label>
        Cuenta
        <select
          name="account"
          value={fields.account}
          onChange={(event) => set({ account: event.currentTarget.value })}
        >
          {accounts.map((account) => (
            <option key={account.name}>{account.name}</option>
          ))}
        </select>
      </label>
      <label>
        Sentido
        <select
          name="direction"
          value={fields.moneyOut ? "out" : "in"}
          // The other direction has other categories: the one chosen no longer applies.
          onChange={(event) =>
            set({ moneyOut: event.currentTarget.value === "out", category: "", asset: "" })
          }
        >
          <option value="out">Salida</option>
          <option value="in">Entrada</option>
        </select>
      </label>
      <label>
        Importe
        <input
          name="amount"
          inputMode="decimal"
          placeholder="12,40"
          required
          value={fields.amount}
          onChange={(event) => set({ amount: event.currentTarget.value })}
        />
      </label>
      <label>
        Fecha
        <input
          name="date"
          type="date"
          required
          value={fields.date}
          onChange={(event) => set({ date: event.currentTarget.value })}
        />
      </label>
      <label>
        Concepto
        <input
          name="memo"
          maxLength={500}
          placeholder="Opcional"
          value={fields.memo}
          onChange={(event) => set({ memo: event.currentTarget.value })}
        />
      </label>
      <label>
        Categoría
        <select
          name="category"
          value={fields.category}
          onChange={(event) => set({ category: event.currentTarget.value })}
        >
          <option value="">Sin elegir: queda pendiente en la Bandeja</option>
          {categories
            .filter((category) => category.kind === kind)
            .map((category) => (
              <option key={category.name} title={category.description}>
                {category.name}
              </option>
            ))}
        </select>
      </label>
      {fields.category === RENTAS && (
        <AssetField assets={assets} value={fields.asset} onChange={(asset) => set({ asset })} />
      )}
      <WriteButton type="submit" className="primary">
        Apuntar
      </WriteButton>
    </form>
  );
}

/** "Apuntado en Efectivo: -12,40 €, confirmado en Ocio." */
function describe(movement: Movement): string {
  const categories = movement.splits.map((split) => split.category).join(", ");
  const status = movement.status === "confirmed" ? "confirmado" : "pendiente en la Bandeja";
  return `Apuntado en ${movement.account}: ${formatCents(movement.amount_cents)}, ${status} en ${categories}.`;
}

/** Today on the device's clock, 'YYYY-MM-DD': toISOString would give the day in UTC. */
function today(): string {
  const now = new Date();
  const two = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${two(now.getMonth() + 1)}-${two(now.getDate())}`;
}
