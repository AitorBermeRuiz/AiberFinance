import { useEffect, useRef, useState } from "react";
import { useReturn } from "../../api/connection.ts";
import type { components } from "../../api/schema.ts";
import { type Read, reader } from "../../api/service.ts";
import { WriteButton } from "../../controls/WriteButton.tsx";
import { formatCents, parseCents } from "../../format/cents.ts";

type Movement = components["schemas"]["Movement"];
type PaymentSplit = components["schemas"]["PaymentSplit"];
type Part = components["schemas"]["Part"];
type Candidate = components["schemas"]["Candidate"];

/** Money in split into parts among the expenses the owner ticks, with amounts they may type: the
 * service computes every part, and the form shows and saves what it last answered. */
export function SplitForm({
  movement,
  who,
  onSplit,
}: {
  movement: Movement;
  who: string;
  onSplit: (parts: Part[]) => void;
}) {
  const refunds = movement.splits.filter((split) => split.refund_of !== null);
  const [ticked, setTicked] = useState(() => refunds.map((split) => split.refund_of as number));
  // Cents typed for an expense, by its id. It opens with the refund parts' own amounts, so the
  // proposal shows as proposed; those are not the owner's, and their first change drops them.
  const [typed, setTyped] = useState(
    () => new Map(refunds.map((split) => [split.refund_of as number, split.amount_cents])),
  );
  const [proposed, setProposed] = useState(true);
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
  // The last read, to repeat it when the connection returns.
  const again = useRef<ReturnType<typeof reader>>(undefined);
  useReturn(() => void again.current?.({ keepShown: true }));
  useEffect(() => {
    // An answer for a query no longer asked is never shown.
    let current = true;
    again.current = reader(
      `/api/movements/${movement.id}/refund-candidates?${query}`,
      "No se ha podido repartir la entrada.",
      (read) => current && setShown({ query, read }),
    );
    void again.current();
    return () => {
      current = false;
    };
  }, [movement.id, query]);

  const owned = () => {
    setProposed(false);
    return proposed ? new Map<number, number>() : new Map(typed);
  };
  const tick = (id: number, on: boolean) => {
    const amounts = owned();
    if (!on) amounts.delete(id);
    setTyped(amounts);
    setTicked(on ? [...ticked, id] : ticked.filter((other) => other !== id));
  };
  // An amount typed ticks its expense.
  const type = (id: number, cents: number) => {
    setTyped(owned().set(id, cents));
    if (!ticked.includes(id)) setTicked([...ticked, id]);
  };

  const split = shown.read.state === "read" ? shown.read.data : null;
  const income = split?.parts.find((part) => part.category);
  return (
    <form
      className="wide"
      aria-label="Repartir en partes"
      onSubmit={(event) => {
        event.preventDefault();
        if (split && shown.query === query) onSplit(split.parts);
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
                onType={(cents) => type(candidate.id, cents)}
              />
            ))}
            {income && (
              <li>
                <span className="merchant">Otros ingresos</span>
                <span className="amount">{formatCents(income.amount_cents)}</span>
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
  onType,
}: {
  candidate: Candidate;
  ticked: boolean;
  part: Part | undefined;
  onTick: (on: boolean) => void;
  onType: (cents: number) => void;
}) {
  const name = candidate.merchant ?? "Sin comercio";
  const shows = part ? formatCents(part.amount_cents) : "";
  const field = useRef<HTMLInputElement>(null);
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
          onBlur={(event) => {
            const field = event.currentTarget;
            if (field.value === field.defaultValue) return;
            const cents = parseCents(field.value);
            // The field shows the service's part, never what was typed: capped at what the expense
            // has left, the part may not change at all.
            field.value = field.defaultValue;
            if (cents !== null) onType(cents);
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
