import { useEffect, useRef, useState } from "react";
import type { components } from "../../api/schema.ts";
import { type Read, useReading } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents, parseCents } from "../../format/cents.ts";
import { paysBackCategory } from "./refunds.ts";

type Movement = components["schemas"]["Movement"];
type PaymentSplit = components["schemas"]["PaymentSplit"];
type Part = components["schemas"]["Part"];
type ChosenPart = components["schemas"]["ChosenPart"];
type Category = components["schemas"]["Category"];
type Candidate = components["schemas"]["Candidate"];

/** The expenses ticked and the cents typed for them, by expense. */
type Chosen = { ticked: number[]; typed: Map<number, number>; isProposed: boolean };

/** Money in split into parts among the expenses the owner ticks, with amounts they may type: the
 * service computes every part, and the form shows and saves what it last answered. What they leave
 * is income, or the refund of the expense category the owner chooses. */
export function SplitForm({
  movement,
  who,
  expenses,
  startWith,
  onSplit,
}: {
  movement: Movement;
  who: string;
  /** The expense categories, one of which the rest may pay back. */
  expenses: Category[];
  /** The expense it opens with ticked, instead of the proposed ones. */
  startWith?: number;
  onSplit: (parts: ChosenPart[]) => void;
}) {
  const refunds = movement.splits.filter((split) => split.refund_of !== null);
  // The proposal, with the refund parts' own amounts: those are not the owner's, so their first
  // change drops them.
  const proposal: Chosen = {
    ticked: refunds.map((split) => split.refund_of as number),
    typed: new Map(refunds.map((split) => [split.refund_of as number, split.amount_cents])),
    isProposed: true,
  };
  // null while the owner changes nothing: the form then follows the proposal, which an upload may
  // change. It is held as shown while they type, and theirs once they choose something.
  const [chosen, setChosen] = useState<Chosen | null>(
    startWith === undefined ? null : { ticked: [startWith], typed: new Map(), isProposed: false },
  );
  const { ticked, typed, isProposed } = chosen ?? proposal;
  // The category the rest pays back; empty, it is income. null until the owner says which: it is
  // then what the payment has, unless that would take in an income of its own too.
  const rests = movement.splits.filter((split) => split.refund_of === null);
  const own = rests.length === 1 && rests[0] && paysBackCategory(rests[0]) ? rests[0].category : "";
  const [picked, setPicked] = useState<string | null>(null);
  const paidBack = picked ?? own ?? "";
  const [text, setText] = useState("");
  const query = new URLSearchParams([
    ...(text.trim() ? [["q", text.trim()]] : []),
    ...ticked.map((id) => ["ticked", String(id)]),
    ...[...typed].map(([id, cents]) => ["typed", `${id}:${cents}`]),
  ]).toString();
  // The last answer, with the query it answers: until the newest has, there is nothing to save.
  const [shown, setShown] = useState<{ query: string; read: Read<PaymentSplit> }>({
    query,
    read: { state: "reading" },
  });
  useReading(
    `/api/movements/${movement.id}/refund-candidates?${query}`,
    "No se ha podido repartir la entrada.",
    (read) => setShown({ query, read }),
  );

  const owned = () => new Map(isProposed ? [] : typed);
  const tick = (id: number, on: boolean) => {
    const amounts = owned();
    if (!on) amounts.delete(id);
    setChosen({
      ticked: on ? [...ticked, id] : ticked.filter((other) => other !== id),
      typed: amounts,
      isProposed: false,
    });
  };
  // An amount typed ticks its expense.
  const type = (id: number, cents: number) => {
    setChosen({
      ticked: ticked.includes(id) ? ticked : [...ticked, id],
      typed: owned().set(id, cents),
      isProposed: false,
    });
  };

  const split = shown.read.state === "read" ? shown.read.data : null;
  const income = split?.parts.find((part) => part.category);
  return (
    <form
      className="wide"
      aria-label="Repartir en partes"
      onSubmit={(event) => {
        event.preventDefault();
        if (!split || shown.query !== query) return;
        onSplit(
          split.parts.map((part) =>
            part === income && paidBack
              ? { amount_cents: part.amount_cents, refund_category: paidBack }
              : part,
          ),
        );
      }}
    >
      <h2>Repartir en partes</h2>
      <p className="muted">
        {who} · +{formatCents(movement.amount_cents)}
      </p>
      <label>
        Buscar otro gasto
        <input
          type="search"
          value={text}
          onChange={(event) => setText(event.currentTarget.value)}
        />
      </label>
      {shown.read.state === "failed" && <p>{shown.read.why}</p>}
      {split && (
        <>
          <ul className="rows" aria-label="Partes">
            {split.candidates.map((candidate) => (
              <CandidateRow
                key={candidate.id}
                candidate={candidate}
                ticked={ticked.includes(candidate.id)}
                part={split.parts.find((part) => part.refund_of === candidate.id)}
                onTick={(on) => tick(candidate.id, on)}
                onTyping={() => setChosen(chosen ?? proposal)}
                onType={(cents) => type(candidate.id, cents)}
                onLeave={() => setChosen(isProposed ? null : chosen)}
              />
            ))}
            {income && (
              <li>
                <span className="merchant">
                  {paidBack ? `Reembolso de ${paidBack}` : "Otros ingresos"}
                </span>
                <span className="amount">{formatCents(income.amount_cents)}</span>
                {expenses.length > 0 && (
                  <label className="wide">
                    El resto es
                    <select
                      value={paidBack}
                      onChange={(event) => setPicked(event.currentTarget.value)}
                    >
                      <option value="">Otros ingresos</option>
                      {expenses.map(({ name, description }) => (
                        <option key={name} value={name} title={description}>
                          Reembolso de {name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </li>
            )}
          </ul>
          <p>
            Repartido {formatCents(split.split_cents)} de {formatCents(split.amount_cents)}
          </p>
        </>
      )}
      <WriteButton
        type="submit"
        className="primary"
        disabled={shown.query !== query || split === null}
      >
        Guardar y confirmar
      </WriteButton>
    </form>
  );
}

/** An expense the payment can pay back: ticked or not, and its part as the service computed it,
 * which the owner may type over. */
function CandidateRow({
  candidate,
  ticked,
  part,
  onTick,
  onTyping,
  onType,
  onLeave,
}: {
  candidate: Candidate;
  ticked: boolean;
  part: Part | undefined;
  onTick: (on: boolean) => void;
  /** An amount is being typed, and is not taken yet. */
  onTyping: () => void;
  onType: (cents: number) => void;
  /** The field was left with no new amount in it. */
  onLeave: () => void;
}) {
  const name = candidate.merchant ?? "Sin comercio";
  const shows = part ? formatCents(part.amount_cents) : "";
  const field = useRef<HTMLInputElement>(null);
  const isTyped = useRef(false);
  // A new part from the service replaces what is in the field, unless the owner is typing in it:
  // that is taken when they leave it.
  useEffect(() => {
    if (field.current && field.current !== document.activeElement) field.current.value = shows;
  }, [shows]);
  const [, month, day] = candidate.date.split("-");
  const when = `${day}/${month}${candidate.time ? ` ${candidate.time}` : ""}`;
  return (
    <li>
      <label className="merchant">
        {/* One line: a label stacks its children. */}
        <span>
          <input
            type="checkbox"
            checked={ticked}
            onChange={(event) => onTick(event.currentTarget.checked)}
          />
          {name}
        </span>
      </label>
      {/* Wrapped, the field keeps its height while the row grows. */}
      <span className="amount">
        <input
          ref={field}
          size={10}
          aria-label={`Parte de ${name}`}
          inputMode="decimal"
          placeholder="—"
          defaultValue={shows}
          onChange={() => {
            isTyped.current = true;
            onTyping();
          }}
          onBlur={(event) => {
            const field = event.currentTarget;
            // The part may have changed under the owner: only what they typed is an amount.
            const isNew = isTyped.current && field.value !== field.defaultValue;
            isTyped.current = false;
            const cents = isNew ? parseCents(field.value) : null;
            // The field shows the service's part, never what was typed: capped at what the expense
            // has left, the part may not change at all.
            field.value = field.defaultValue;
            if (cents !== null) onType(cents);
            else onLeave();
          }}
          onKeyDown={(event) => {
            // Enter takes the amount; it does not save the parts computed before it.
            if (event.key === "Enter") {
              event.preventDefault();
              event.currentTarget.blur();
            }
          }}
        />
      </span>
      <span className="muted wide">
        {when} · le quedan {formatCents(candidate.remaining_cents)}
      </span>
    </li>
  );
}
