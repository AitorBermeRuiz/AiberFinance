import { useState } from "react";
import type { components } from "../../api/schema.ts";
import { useReadAnew } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents, parseCents } from "../../format/cents.ts";
import { type Asset, AssetField, RENTAS } from "../assets/AssetField.tsx";
import { CategoryName } from "../categories/CategoryName.tsx";
import { lacksExpense } from "./lacksExpense.ts";
import { isRefund, OtherExpenseForm } from "./OtherExpenseForm.tsx";
import { SplitForm } from "./SplitForm.tsx";

type Movement = components["schemas"]["Movement"];
type Category = components["schemas"]["Category"];
type ExpectedRefund = components["schemas"]["ExpectedRefund"];
type Part = components["schemas"]["Part"];
type Frequency = components["schemas"]["Marked"]["frequency"];
// The forms a row opens under it.
export type Form = "category" | "expected" | "other" | "repeat" | "rule" | "split" | "transfer";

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
  onOther,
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
  /** Makes money in the refund of that expense, which confirms it; whether it did. */
  onOther: (expense: number) => Promise<boolean>;
  onAddRule: (match_text: string, category: string) => void;
  /** Marks the expense as repeating, which makes its rule a recurring payment; whether it did. */
  onRepeat: (frequency: Frequency) => Promise<boolean>;
}) {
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
  // Its first action is then to choose the expense: confirmed as it is, it is income.
  const choosesExpense = lacksExpense(movement);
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
        {choosesExpense && (
          <button
            type="button"
            className="primary"
            aria-expanded={open === "other"}
            onClick={() => toggle("other")}
          >
            Elegir gasto
          </button>
        )}
        <WriteButton
          className={choosesExpense ? undefined : "primary"}
          onClick={needsAsset ? () => setOpen("category") : onConfirm}
        >
          Confirmar
        </WriteButton>
        {aiCategory && (
          <WriteButton
            onClick={() =>
              aiCategory.category === RENTAS
                ? setOpen("category")
                : onChoose(aiCategory.category, "", null)
            }
          >
            {aiCategory.category}, según la IA
          </WriteButton>
        )}
        {aiParts && (
          <WriteButton onClick={() => void split(aiParts)}>
            {aiParts.map((part) => part.category ?? "Reembolso").join(", ")}, según la IA
          </WriteButton>
        )}
        {isRefund(movement) && (
          <button type="button" aria-expanded={open === "other"} onClick={() => toggle("other")}>
            Es de otro gasto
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
      {open === "other" && (
        <OtherExpenseForm movement={movement} who={who} onChoose={onOther} onSplit={split} />
      )}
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
      <WriteButton type="submit" className="primary">
        Guardar
      </WriteButton>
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
        <WriteButton key={fraction} onClick={() => onExpect({ fraction })}>
          {fraction}
        </WriteButton>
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
      <WriteButton type="submit" className="primary">
        Guardar
      </WriteButton>
      {owed > 0 && <WriteButton onClick={() => onExpect({})}>Quitar la marca</WriteButton>}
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
      <WriteButton type="submit" className="primary">
        Guardar
      </WriteButton>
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
  // null until the owner picks one, or types something for the one shown: an upload that ends may
  // change the proposal, and with it the category, under what is typed.
  const [picked, setPicked] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [asset, setAsset] = useState(proposedAsset);
  const category = picked ?? preselected(proposed, choices);
  const keepCategory = () => setPicked(category ?? null);
  const typeAsset = (typed: string) => {
    setAsset(typed);
    keepCategory();
  };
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
      {category === RENTAS && <AssetField assets={assets} value={asset} onChange={typeAsset} />}
      <label>
        Nota
        <input
          name="note"
          maxLength={500}
          placeholder="Opcional"
          value={note}
          onChange={(event) => {
            setNote(event.currentTarget.value);
            keepCategory();
          }}
        />
      </label>
      <WriteButton type="submit" className="primary">
        Guardar y confirmar
      </WriteButton>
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
  const [picked, setPicked] = useState<string | null>(null);
  const category = picked ?? preselected(proposed, choices);
  // Another category's rule is not offered while this one's is read.
  const [suggestion] = useReadAnew(
    category === undefined
      ? null
      : `/api/movements/${id}/rule-suggestion?category=${encodeURIComponent(category)}`,
    "No se ha podido leer la regla.",
  );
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
      <WriteButton type="submit" className="primary" disabled={suggestion.state !== "read"}>
        Crear regla
      </WriteButton>
    </form>
  );
}
