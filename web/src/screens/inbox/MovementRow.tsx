import { useEffect, useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, reader, useWriting } from "../../api/service.ts";
import { formatCents, parseCents } from "../../format/cents.ts";
import { type Asset, AssetField, RENTAS } from "../assets/AssetField.tsx";
import { CategoryName } from "../categories/CategoryName.tsx";
import { SplitForm } from "./SplitForm.tsx";

type Movement = components["schemas"]["Movement"];
type Category = components["schemas"]["Category"];
type ExpectedRefund = components["schemas"]["ExpectedRefund"];
type RuleSuggestion = components["schemas"]["RuleSuggestion"];
type Part = components["schemas"]["Part"];
type Frequency = components["schemas"]["Marked"]["frequency"];
// The forms a row opens under it.
export type Form = "category" | "expected" | "repeat" | "rule" | "split" | "transfer";

const FRACTIONS = ["1/2", "2/3", "3/4"] as const;

export function MovementRow({
  movement,
  under,
  startOpen = null,
  categories,
  assets,
  accounts,
  onConfirm,
  onChoose,
  onExpect,
  onTransfer,
  onSplit,
  onAddRule,
  onRepeat,
}: {
  movement: Movement;
  /** It sits below the expense it is proposed to pay back. */
  under: boolean;
  /** The form the row opens on, if any. */
  startOpen?: Form | null;
  /** Every category, of which the row offers those of the movement's direction; null until
   * they arrive, and the row then offers no change of category. */
  categories: Category[] | null;
  /** Every asset, which an income in Rentas says it comes from; empty until they arrive. */
  assets: Asset[];
  /** Every account's name, of which the row offers the others as a transfer's; null until they
   * arrive, and the row then offers no transfer. */
  accounts: string[] | null;
  onConfirm: () => void;
  onChoose: (category: string, note: string, asset: string | null) => void;
  /** Marks the expense expected refund, or clears the mark with neither field; whether it did. */
  onExpect: (expected: ExpectedRefund) => Promise<boolean>;
  /** Makes the movement a transfer with that account, which does not confirm it; whether it did. */
  onTransfer: (account: string) => Promise<boolean>;
  /** Splits money in into parts, which confirms it; whether it did. */
  onSplit: (parts: Part[]) => Promise<boolean>;
  onAddRule: (match_text: string, category: string) => void;
  /** Marks the expense as repeating, which makes its rule a recurring payment; whether it did. */
  onRepeat: (frequency: Frequency) => Promise<boolean>;
}) {
  const busy = useWriting();
  // The form open under the row, if any.
  const [open, setOpen] = useState<Form | null>(startOpen);
  const toggle = (form: Form) => setOpen(open === form ? null : form);
  // Marking does not confirm, so the row stays: its form closes instead. Refused, it stays
  // open with what was typed, to correct it.
  const expect = async (expected: ExpectedRefund) => {
    if (await onExpect(expected)) setOpen(null);
  };
  const transfer = async (account: string) => {
    if (await onTransfer(account)) setOpen(null);
  };
  const repeat = async (frequency: Frequency) => {
    if (await onRepeat(frequency)) setOpen(null);
  };
  const split = async (parts: Part[]) => {
    if (await onSplit(parts)) setOpen(null);
  };
  // A transfer has no splits: it says the other account instead.
  const proposed = movement.transfer
    ? `Traspaso ${movement.transfer.direction === "out" ? "a" : "desde"} ${movement.transfer.other_account}`
    : movement.splits.flatMap((split, index) => [
        index > 0 ? ", " : "",
        split.category ? <CategoryName key={index} name={split.category} /> : "Reembolso",
      ]);
  const others = accounts?.filter((account) => account !== movement.account) ?? [];
  // Money in names its contact. A transfer says neither who nor what.
  const who =
    movement.display_name ??
    movement.merchant ??
    movement.contact ??
    (movement.amount_cents < 0 ? "Sin comercio" : "Sin contacto");
  // Money out takes an expense category; money in, an income one: it is income, not a refund.
  const moneyIn = movement.amount_cents > 0;
  const choices =
    categories?.filter((category) => category.kind === (moneyIn ? "income" : "expense")) ?? [];
  // Not before the categories arrive: an empty picker would send no category. A captured transfer
  // side has no splits; a category undoes the transfer, as the service removes its created side.
  const canChoose =
    choices.length > 0 && (movement.splits.length === 1 || movement.transfer?.side === "captured");
  const isExpense = movement.splits.some((split) => split.kind === "expense");
  // A rule looks for the bank's text, which only a captured expense has.
  const canAddRule = canChoose && isExpense && movement.merchant !== null;
  // The AI's, when it differs from the proposal: an expense's category, or the parts of money
  // in, offered also when the proposal split it.
  const alternative = movement.proposal?.alternative;
  const aiCategory = canChoose && alternative && "category" in alternative ? alternative : null;
  const aiParts = alternative && "parts" in alternative ? alternative.parts : null;
  // Nothing once collected: the mark clears by itself.
  const owed = movement.owed_cents ?? 0;
  // Rentas without its asset is refused whichever way it is confirmed: ask for the asset instead.
  const needsAsset = canChoose && movement.splits.some((s) => s.category === RENTAS && !s.asset);
  return (
    <li className={under ? "under" : undefined}>
      <span className="merchant">
        {who}
        {movement.recurring && (
          <span className="recurring-mark" role="img" aria-label="Recurrente" title="Recurrente">
            {" "}
            ↻
          </span>
        )}
      </span>
      <span className="amount">{formatCents(movement.amount_cents)}</span>
      <span className="muted">{movement.date}</span>
      {movement.memo && <span className="muted">{movement.memo}</span>}
      <div className="proposal">
        <span>{proposed}</span>
        {/* Turned into a transfer by the owner, its proposal's reason no longer applies. */}
        {movement.proposal &&
          (!movement.transfer || movement.proposal.basis === "received_transfer") && (
            <span className="muted">{movement.proposal.reason}</span>
          )}
      </div>
      {owed > 0 && <span className="wide">Por cobrar: {formatCents(owed)}</span>}
      <div className="actions">
        <button
          type="button"
          className="primary"
          disabled={busy}
          onClick={needsAsset ? () => setOpen("category") : onConfirm}
        >
          Confirmar
        </button>
        {aiCategory && (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              aiCategory.category === RENTAS
                ? setOpen("category")
                : onChoose(aiCategory.category, "", null)
            }
          >
            {aiCategory.category}, según la IA
          </button>
        )}
        {aiParts && (
          <button type="button" disabled={busy} onClick={() => void split(aiParts)}>
            {aiParts.map((part) => part.category ?? "Reembolso").join(", ")}, según la IA
          </button>
        )}
        {canChoose && (
          <button
            type="button"
            aria-expanded={open === "category"}
            onClick={() => toggle("category")}
          >
            {moneyIn ? "Es un ingreso" : "Cambiar categoría"}
          </button>
        )}
        {moneyIn && (
          <button type="button" aria-expanded={open === "split"} onClick={() => toggle("split")}>
            Repartir en partes
          </button>
        )}
        {others.length > 0 && (
          <button
            type="button"
            aria-expanded={open === "transfer"}
            onClick={() => toggle("transfer")}
          >
            Es un traspaso
          </button>
        )}
        {isExpense && (
          <button
            type="button"
            aria-expanded={open === "expected"}
            onClick={() => toggle("expected")}
          >
            Por cobrar
          </button>
        )}
        {canAddRule && !movement.recurring && (
          <button type="button" aria-expanded={open === "repeat"} onClick={() => toggle("repeat")}>
            Se repite
          </button>
        )}
        {canAddRule && (
          <button type="button" aria-expanded={open === "rule"} onClick={() => toggle("rule")}>
            Añadir regla
          </button>
        )}
      </div>
      {open === "expected" && <ExpectedRefundForm owed={owed} onExpect={expect} />}
      {open === "transfer" && <TransferForm others={others} onTransfer={transfer} />}
      {open === "split" && <SplitForm movement={movement} who={who} onSplit={split} />}
      {open === "category" && (
        <CategoryForm
          // A refund has no category, nor a transfer: the permanent one is preselected.
          proposed={movement.splits[0]?.category ?? null}
          proposedAsset={movement.splits[0]?.asset ?? ""}
          choices={choices}
          assets={assets}
          onChoose={onChoose}
        />
      )}
      {open === "repeat" && <RepeatForm onRepeat={repeat} />}
      {open === "rule" && (
        <RuleForm
          id={movement.id}
          proposed={movement.splits[0]?.category ?? null}
          choices={choices}
          onAddRule={onAddRule}
        />
      )}
    </li>
  );
}

/** How often an expense repeats: it becomes a recurring payment from what it already says. */
export function RepeatForm({ onRepeat }: { onRepeat: (frequency: Frequency) => void }) {
  const busy = useWriting();
  const [frequency, setFrequency] = useState<Frequency>("monthly");
  return (
    <form
      className="actions"
      aria-label="Se repite"
      onSubmit={(event) => {
        event.preventDefault();
        onRepeat(frequency);
      }}
    >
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
      <button type="submit" className="primary" disabled={busy}>
        Guardar
      </button>
    </form>
  );
}

/** What the owner expects back of an expense. It holds what is typed for as long as it is
 * open, and its row closes it only once the service has marked the expense. */
function ExpectedRefundForm({
  owed,
  onExpect,
}: {
  owed: number;
  onExpect: (expected: ExpectedRefund) => void;
}) {
  const busy = useWriting();
  const [amount, setAmount] = useState("");
  return (
    <form
      className="actions"
      aria-label="Por cobrar"
      onSubmit={(event) => {
        event.preventDefault();
        const cents = parseCents(amount);
        if (cents !== null) onExpect({ amount_cents: cents });
      }}
    >
      {/* The service works out the fraction of what the expense cost. */}
      {FRACTIONS.map((fraction) => (
        <button key={fraction} type="button" disabled={busy} onClick={() => onExpect({ fraction })}>
          {fraction}
        </button>
      ))}
      <label>
        Otro importe
        <input
          name="amount"
          inputMode="decimal"
          placeholder="12,40"
          pattern="\d+([.,]\d{1,2})?"
          title="En euros, como 12,40"
          required
          value={amount}
          onChange={(event) => {
            setAmount(event.currentTarget.value);
            // Nothing expected back is no mark: the service would refuse it.
            event.currentTarget.setCustomValidity(
              parseCents(event.currentTarget.value) === 0
                ? "Escribe un importe mayor que cero."
                : "",
            );
          }}
        />
      </label>
      <button type="submit" className="primary" disabled={busy}>
        Guardar
      </button>
      {owed > 0 && (
        <button type="button" disabled={busy} onClick={() => onExpect({})}>
          Quitar la marca
        </button>
      )}
    </form>
  );
}

/** The other account of a transfer, among the others than the movement's own. */
function TransferForm({
  others,
  onTransfer,
}: {
  others: string[];
  onTransfer: (account: string) => void;
}) {
  const busy = useWriting();
  const [account, setAccount] = useState(others[0]);
  return (
    <form
      className="actions"
      aria-label="Es un traspaso"
      onSubmit={(event) => {
        event.preventDefault();
        if (account !== undefined) onTransfer(account);
      }}
    >
      <label>
        Otra cuenta
        <select
          name="account"
          value={account}
          onChange={(event) => setAccount(event.currentTarget.value)}
        >
          {others.map((other) => (
            <option key={other}>{other}</option>
          ))}
        </select>
      </label>
      <button type="submit" className="primary" disabled={busy}>
        Guardar
      </button>
    </form>
  );
}

/** Another category for a movement, and why. What it shows chosen is what it sends: the
 * proposed category or, when that is not one of the choices, the permanent one, listed last. */
function CategoryForm({
  proposed,
  proposedAsset,
  choices,
  assets,
  onChoose,
}: {
  proposed: string | null;
  /** The asset the proposal carries, if any. */
  proposedAsset: string;
  choices: Category[];
  assets: Asset[];
  onChoose: (category: string, note: string, asset: string | null) => void;
}) {
  const busy = useWriting();
  // null until the owner picks one.
  const [picked, setPicked] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [asset, setAsset] = useState(proposedAsset);
  const category = picked ?? preselected(proposed, choices);
  return (
    <form
      className="actions"
      onSubmit={(event) => {
        event.preventDefault();
        if (category !== undefined)
          onChoose(category, note, category === RENTAS ? asset || null : null);
      }}
    >
      <label>
        Categoría
        <select
          name="category"
          value={category}
          onChange={(event) => setPicked(event.currentTarget.value)}
        >
          {choices.map((choice) => (
            <option key={choice.name} title={choice.description}>
              {choice.name}
            </option>
          ))}
        </select>
      </label>
      {category === RENTAS && <AssetField assets={assets} value={asset} onChange={setAsset} />}
      <label>
        Nota
        <input
          name="note"
          maxLength={500}
          placeholder="Opcional"
          value={note}
          onChange={(event) => setNote(event.currentTarget.value)}
        />
      </label>
      <button type="submit" className="primary" disabled={busy}>
        Guardar y confirmar
      </button>
    </form>
  );
}

/** The proposed category when it is one of the choices; otherwise the permanent one, listed last. */
function preselected(proposed: string | null, choices: Category[]): string | undefined {
  const offered = choices.find((choice) => choice.name === proposed) ?? choices.at(-1);
  return offered?.name;
}

/** A rule from an expense, shown as the service words it before it is created: the text it
 * looks for, cleaned from the bank's, and its sentence, asked again for each category picked. */
export function RuleForm({
  id,
  proposed,
  choices,
  onAddRule,
}: {
  id: number;
  proposed: string | null;
  choices: Category[];
  onAddRule: (match_text: string, category: string) => void;
}) {
  const busy = useWriting();
  const [picked, setPicked] = useState<string | null>(null);
  const category = picked ?? preselected(proposed, choices);
  const [suggestion, setSuggestion] = useState<Read<RuleSuggestion>>({ state: "reading" });
  useEffect(() => {
    if (category === undefined) return;
    // An answer for a category no longer picked is never shown.
    let current = true;
    setSuggestion({ state: "reading" });
    reader(
      `/api/movements/${id}/rule-suggestion?category=${encodeURIComponent(category)}`,
      "No se ha podido leer la regla.",
      (read) => current && setSuggestion(read),
    )();
    return () => {
      current = false;
    };
  }, [id, category]);
  return (
    <form
      className="actions"
      aria-label="Añadir regla"
      onSubmit={(event) => {
        event.preventDefault();
        if (suggestion.state === "read")
          onAddRule(suggestion.data.match_text, suggestion.data.category);
      }}
    >
      <label>
        Categoría
        <select
          name="category"
          value={category}
          onChange={(event) => setPicked(event.currentTarget.value)}
        >
          {choices.map((choice) => (
            <option key={choice.name} title={choice.description}>
              {choice.name}
            </option>
          ))}
        </select>
      </label>
      <p className="muted wide">
        {suggestion.state === "reading"
          ? "Leyendo la regla…"
          : suggestion.state === "failed"
            ? suggestion.why
            : `Busca «${suggestion.data.match_text}» en el comercio: ${suggestion.data.sentence}`}
      </p>
      <button type="submit" className="primary" disabled={busy || suggestion.state !== "read"}>
        Crear regla
      </button>
    </form>
  );
}
