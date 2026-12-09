import { type FormEvent, useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { formatCents, parseCents } from "../../format/cents.ts";

type Account = components["schemas"]["Account"];
type Category = components["schemas"]["Category"];
type Movement = components["schemas"]["Movement"];

type Choices =
  | { state: "reading" }
  | { state: "failed" }
  | { state: "read"; accounts: Account[]; categories: Category[] };

/** The "+" screen: the owner enters a movement by hand. With a category it is confirmed;
 * without one it waits in the inbox with what the service proposes. */
export function NewMovementScreen() {
  const [choices, setChoices] = useState<Choices>({ state: "reading" });
  const [moneyOut, setMoneyOut] = useState(true);
  const [outcome, setOutcome] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const read = <T,>(path: string) =>
      fetch(path).then((response) => {
        if (!response.ok) throw new Error(`GET ${path} answered ${response.status}`);
        return response.json() as Promise<T>;
      });
    Promise.all([
      read<{ accounts: Account[] }>("/api/accounts"),
      read<{ categories: Category[] }>("/api/categories"),
    ]).then(
      ([{ accounts }, { categories }]) =>
        setChoices({
          state: "read",
          // Inversiones only moves by transfers: nothing is typed into it.
          accounts: accounts.filter((account) => account.kind !== "investments"),
          categories,
        }),
      () => setChoices({ state: "failed" }),
    );
  }, []);

  async function enter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    const cents = parseCents(String(data.get("amount")));
    if (cents === null || cents === 0) {
      setOutcome("Escribe el importe en euros, como 12,40.");
      return;
    }
    setBusy(true);
    const response = await fetch("/api/movements", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        account: data.get("account"),
        amount_cents: moneyOut ? -cents : cents,
        date: data.get("date"),
        memo: data.get("memo") || null,
        category: data.get("category") || null,
      }),
    }).catch(() => null);
    const body = await response?.json().catch(() => null);
    if (response?.ok) {
      form.reset();
      setOutcome(describe(body as Movement));
    } else {
      setOutcome(body?.detail ?? "No se ha podido apuntar.");
    }
    setBusy(false);
  }

  const kind = moneyOut ? "expense" : "income";
  return (
    <section className="card" aria-busy={choices.state === "reading"}>
      <h1>Apuntar un movimiento</h1>
      <p role="status">
        {choices.state === "failed" ? "No se han podido leer las cuentas." : outcome}
      </p>
      {choices.state === "read" && (
        <form className="entry" onSubmit={enter}>
          <label>
            Cuenta
            <select
              name="account"
              defaultValue={choices.accounts.find((account) => account.kind === "cash")?.name}
            >
              {choices.accounts.map((account) => (
                <option key={account.name}>{account.name}</option>
              ))}
            </select>
          </label>
          <label>
            Sentido
            <select
              name="direction"
              value={moneyOut ? "out" : "in"}
              onChange={(event) => setMoneyOut(event.target.value === "out")}
            >
              <option value="out">Salida</option>
              <option value="in">Entrada</option>
            </select>
          </label>
          <label>
            Importe
            <input name="amount" inputMode="decimal" placeholder="12,40" required />
          </label>
          <label>
            Fecha
            <input name="date" type="date" defaultValue={today()} required />
          </label>
          <label>
            Concepto
            <input name="memo" maxLength={500} placeholder="Opcional" />
          </label>
          <label>
            Categoría
            <select name="category" key={kind}>
              <option value="">Sin elegir: queda pendiente en la Bandeja</option>
              {choices.categories
                .filter((category) => category.kind === kind)
                .map((category) => (
                  <option key={category.name} title={category.description}>
                    {category.name}
                  </option>
                ))}
            </select>
          </label>
          <button type="submit" disabled={busy}>
            Apuntar
          </button>
        </form>
      )}
    </section>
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
